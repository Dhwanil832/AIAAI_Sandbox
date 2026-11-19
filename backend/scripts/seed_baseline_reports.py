"""
seed_baseline_reports.py
─────────────────────────
Seeds realistic baseline incident reports under the coder (Code) account.
These are is_baseline=True so every sandbox visitor sees them on the dashboard.

Run from the backend/ directory:
    python scripts/seed_baseline_reports.py

Safe to re-run — checks for existing baseline reports first.
Pass --force to wipe and re-seed all baseline reports.
"""

import sys
import os
import asyncio
import argparse
import copy
import re
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import SessionLocal
from models.report import IncidentReport
from models.user import User
from core.qdrant import upsert_incident, ensure_collection_exists, delete_points
from agents.similarity import find_similar
from models.vision import VisionThread
from models.notification import Notification

# ── Sample reports ─────────────────────────────────────────────────────────────

SAMPLE_REPORTS = [
    # 1. Personal Injury — burn, flagged, critical
    {
        "report_json": {
            "basic_info": {
                "incident_type": "Personal Injuries",
                "datetime": "2025-06-12 08:45",
                "shift": "morning",
                "location": "Hot Rolling Mill — Bay 3",
                "person_involved": "James Thornton",
                "person_type": "employee",
                "actions_taken": "Immediate first aid applied, area supervisor notified, James transported to on-site medical center, equipment shut down, incident area cordoned off.",
                "severity": "high",
            },
            "injury_data": {
                "accident_type": "Contact with hot surface",
                "accident_agent": "Runout table roller — surface temperature ~280°C",
                "injury_type": "Thermal burns",
                "injury_agent": "Direct skin contact with unguarded roller surface",
                "sif_case": "No",
            },
            "near_miss_data": {},
            "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "James Thornton, a mill employee on the morning shift, sustained thermal burns to his "
                "right forearm after accidental contact with an unguarded runout table roller in Bay 3 "
                "of the Hot Rolling Mill. The roller surface was operating at approximately 280°C. "
                "First aid was administered immediately and James was transferred to the on-site medical "
                "center. The equipment was shut down and the area cordoned off pending inspection. "
                "No SIF classification. Investigation to focus on guarding adequacy and PPE compliance."
            ),
            "chat_history": [
                {"content": "Hi, I'm your Safety Investigation Assistant. I'm here to help document what happened. Please tell me about the incident — describe it in your own words.", "is_user": False},
                {"content": "James burned his arm on one of the rollers in Bay 3 this morning, around quarter to nine. He touched the runout table and the surface was way hotter than it looked.", "is_user": True},
                {"content": "Thank you for telling me. I'm sorry to hear James was hurt. To make sure I document this accurately — was James wearing the standard PPE for that area, and was there any guarding on that part of the runout table at the time?", "is_user": False},
                {"content": "He had his gloves on but not the heat-resistant ones — he grabbed the standard leather pair by mistake. And no, there was no guard on that section, there's been a work order for it for about two weeks but it hadn't been done yet.", "is_user": True},
                {"content": "That's important context. What happened immediately after the burn — who responded, and where was James taken?", "is_user": False},
                {"content": "I was right there. I called the shift supervisor straight away, we applied first aid from the kit and then got him over to the on-site medical center. We shut the equipment down and put up the cordon before anyone else could get near it.", "is_user": True},
                {"content": "Good response. How would you rate the severity of James's injury — low, medium, high, or critical?", "is_user": False},
                {"content": "I'd say high. The burns were on his right forearm, looked second degree in places. He's going to need time off.", "is_user": True},
                {"content": "Understood. Last thing — given the nature of this incident, do you consider this a Serious Injury or Fatality potential case, a SIF case?", "is_user": False},
                {"content": "No, I don't think so. It was serious but not life-threatening. The medical team confirmed no risk to life.", "is_user": True},
                {"content": "Thank you. I have everything I need. Here's a summary of what we've recorded — James Thornton, employee, thermal burns to right forearm from unguarded runout table roller in Hot Rolling Mill Bay 3 at 08:45 on 12 June. High severity, not SIF. PPE non-compliance and outstanding guarding work order are both noted. Does everything look correct?", "is_user": False},
                {"content": "Yes, that's all correct.", "is_user": True},
            ],
            "witness_accounts": [],
        },
        "flagged": True,
        "flag_reason": "High-severity injury — guarding failure suspected",
        "status": "under_review",
        "days_ago": 160,
    },

    # 2. Near Miss — forklift, SIF yes
    {
        "report_json": {
            "basic_info": {
                "incident_type": "Near Miss",
                "datetime": "2025-07-03 14:20",
                "shift": "afternoon",
                "location": "Warehouse C — Aisle 7",
                "person_involved": "Maria Santos",
                "person_type": "employee",
                "actions_taken": "Worker moved to safety, forklift operator instructed to stop, area supervisor called, near-miss form initiated, blind corner mirror checked (found fogged).",
                "severity": "high",
            },
            "near_miss_data": {
                "sif_case": "Yes",
                "life_saving_rules": "Pedestrian and vehicle segregation — worker entered active forklift zone without visual clearance.",
            },
            "injury_data": {},
            "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "Maria Santos narrowly avoided being struck by a moving forklift in Aisle 7 of Warehouse C "
                "during the afternoon shift. The corner mirror at the aisle junction was heavily fogged and "
                "provided no useful visibility. Maria entered the active vehicle zone without sighting the "
                "approaching forklift. The operator braked in time; no physical contact occurred. "
                "Classified as a SIF potential event due to pedestrian-vehicle proximity. "
                "Immediate action: mirror replaced, area re-marked, and operator briefed. "
                "Root-cause review of pedestrian routing under way."
            ),
            "chat_history": [
                {"content": "Hi, I'm your Safety Investigation Assistant. I'm here to help document what happened. Please tell me about the incident — describe it in your own words.", "is_user": False},
                {"content": "Maria nearly got hit by a forklift in Aisle 7 of Warehouse C this afternoon. She came around the corner and the forklift was right there. Driver stopped just in time.", "is_user": True},
                {"content": "That sounds frightening — I'm glad she wasn't hurt. What time did this happen, and was Maria on her regular walking route through the warehouse?", "is_user": False},
                {"content": "Around 2:20 in the afternoon. Yes, that's the normal pedestrian path between the staging area and the dispatch office. Everyone uses it.", "is_user": True},
                {"content": "Was there anything that prevented Maria or the forklift operator from seeing each other before the near-miss — poor lighting, blind corner, anything like that?", "is_user": False},
                {"content": "There's a corner mirror at that junction but when I went to check it afterward it was completely fogged over — useless. So neither of them had any warning.", "is_user": True},
                {"content": "That's a significant factor. What immediate actions were taken after this happened?", "is_user": False},
                {"content": "We pulled Maria to the side, told the driver to stop and stay put, called the area supervisor. I started this near-miss form and had someone check the mirror. Mirror's been swapped out already. We also re-painted the pedestrian markings on that aisle, they were pretty faded.", "is_user": True},
                {"content": "Good. Considering how close the forklift was to Maria, would you classify this as a SIF — a Serious Injury or Fatality potential case?", "is_user": False},
                {"content": "Absolutely yes. If that driver had been going any faster or hadn't been paying attention she would have been hit. Pedestrian versus forklift at that speed is fatal.", "is_user": True},
                {"content": "Agreed. Which life-saving rules apply here?", "is_user": False},
                {"content": "Pedestrian and vehicle segregation. Maria walked into an active vehicle zone without confirming it was clear, and the zone wasn't properly controlled.", "is_user": True},
                {"content": "Thank you Maria. I have a complete picture. This will be logged as a high-severity near miss with SIF classification in Warehouse C, Aisle 7 at 14:20. The fogged mirror, pedestrian routing, and vehicle segregation controls are all documented. Does that look right?", "is_user": False},
                {"content": "Yes that's everything.", "is_user": True},
            ],
            "witness_accounts": [
                {
                    "username": "admin",
                    "submitted_at": "2025-07-03T16:45:00",
                    "account": "I was operating the forklift at the time. I was travelling at standard warehouse speed, approximately 8 km/h, and had no visual of the pedestrian zone ahead due to the load I was carrying slightly blocking my forward sightline on the left. I heard someone shout and braked immediately. I estimate I stopped within half a metre of the worker. I did not see any pedestrian warning at the junction before the incident. The mirror that is supposed to give visibility around that corner was clearly not functional — I've raised concerns about it before but couldn't say if that was formally logged."
                }
            ],
        },
        "flagged": True,
        "flag_reason": "SIF potential — pedestrian struck by vehicle scenario",
        "status": "approved",
        "days_ago": 128,
    },

    # 3. Equipment Damage — crane cable, significant cost
    {
        "report_json": {
            "basic_info": {
                "incident_type": "Equipment Damage",
                "datetime": "2025-07-18 06:10",
                "shift": "morning",
                "location": "Melt Shop — Crane Bay 1",
                "person_involved": "David Okonkwo",
                "person_type": "employee",
                "actions_taken": "Crane operation halted immediately, maintenance team called, crane bay evacuated, safety officer on scene within 10 minutes.",
                "severity": "medium",
            },
            "equipment_damage_data": {
                "damage_amount": "~$18,000 USD (crane wire rope replacement + downtime)",
                "activity_type": "Ladle transfer during heat",
                "incident_activity": "Overhead crane transferring steel ladle between positions",
                "incident_agent": "Wire rope — 3 broken wires detected mid-operation, crane halted before full failure",
            },
            "injury_data": {},
            "near_miss_data": {},
        },
        "context_document": {
            "ai_summary": (
                "During a ladle transfer in Crane Bay 1 of the Melt Shop, crane operator David Okonkwo "
                "detected abnormal vibration and immediately stopped the lift. Inspection revealed three "
                "broken wires in the hoist wire rope. The crane was taken out of service; estimated repair "
                "and downtime cost is approximately $18,000. No injuries occurred. Preliminary assessment "
                "suggests the rope was approaching end-of-life and the last documented inspection was "
                "36 days prior. Maintenance schedule review initiated."
            ),
            "chat_history": [
                {"content": "Hi, I'm your Safety Investigation Assistant. I'm here to help document what happened. Please tell me about the incident — describe it in your own words.", "is_user": False},
                {"content": "I was doing a ladle transfer in Crane Bay 1 this morning just after six. About halfway through the lift I felt a vibration in the cab that wasn't normal — kind of a juddering. I put the crane down straight away and called maintenance.", "is_user": True},
                {"content": "Good instinct stopping when you did. What did maintenance find when they inspected?", "is_user": False},
                {"content": "Three broken wires in the hoist rope. They said if I'd kept going it could have dropped the ladle. Rope's being replaced now.", "is_user": True},
                {"content": "When was the crane wire rope last inspected, do you know?", "is_user": False},
                {"content": "That's what everyone's trying to figure out. The logbook shows 36 days ago, which is over the monthly schedule. It should have been done last week but it got pushed.", "is_user": True},
                {"content": "What's the estimated cost of the damage — rope replacement plus any downtime?", "is_user": False},
                {"content": "Maintenance said around 18,000 dollars once you add the rope, the labour, and the production delay. We lost about four hours on that furnace.", "is_user": True},
                {"content": "Was anyone else in the crane bay when this happened, and were there any injuries?", "is_user": False},
                {"content": "No injuries. I evacuated the bay as soon as I put the load down, before I even called maintenance. Standard procedure.", "is_user": True},
                {"content": "I have everything I need. Crane wire rope failure during ladle transfer in Melt Shop Crane Bay 1 at 06:10, medium severity, approximately $18,000 in damage, no injuries, maintenance schedule overdue. Does that look correct?", "is_user": False},
                {"content": "That's correct.", "is_user": True},
            ],
            "witness_accounts": [],
        },
        "flagged": False,
        "flag_reason": None,
        "status": "approved",
        "days_ago": 97,
    },

    # 4. Personal Injury — slip/fall, low severity
    {
        "report_json": {
            "basic_info": {
                "incident_type": "Personal Injuries",
                "datetime": "2025-07-22 10:55",
                "shift": "morning",
                "location": "Maintenance Workshop — Floor B",
                "person_involved": "Carlos Rivera",
                "person_type": "contractor",
                "actions_taken": "First aid administered on-site, no hospital transfer required, area cleaned and anti-slip mat placed, contractor supervisor informed.",
                "severity": "low",
            },
            "injury_data": {
                "accident_type": "Slip and fall",
                "accident_agent": "Hydraulic fluid spill on workshop floor",
                "injury_type": "Soft tissue bruising — left knee",
                "injury_agent": "Impact with concrete floor",
                "sif_case": "No",
            },
            "near_miss_data": {},
            "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "Contractor Carlos Rivera slipped on a hydraulic fluid spill in Floor B of the Maintenance "
                "Workshop and fell, sustaining minor bruising to his left knee. First aid was sufficient; "
                "no hospital transfer was needed. The spill originated from a fitting on a nearby hydraulic "
                "press that had been flagged for repair the previous day but not yet addressed. "
                "Fitting repaired same day, anti-slip mat placed. No SIF classification."
            ),
            "chat_history": [
                {"content": "Hi, I'm your Safety Investigation Assistant. I'm here to help document what happened. Please tell me about the incident — describe it in your own words.", "is_user": False},
                {"content": "Carlos slipped in the workshop around eleven this morning. There was hydraulic fluid on the floor near press number four, he didn't see it and went down on his knee.", "is_user": True},
                {"content": "I'm sorry to hear that. Is Carlos a direct employee or a contractor, and how serious is the injury?", "is_user": False},
                {"content": "He's a contractor, here for the press maintenance. The knee is bruised but he walked it off — we gave him first aid, no need for hospital.", "is_user": True},
                {"content": "Where did the hydraulic fluid come from? Was there a known leak?", "is_user": False},
                {"content": "Yes, there's a fitting on press four that's been leaking. It was flagged yesterday but the repair wasn't scheduled until tomorrow. Should have had a drip tray under it at minimum.", "is_user": True},
                {"content": "What was done immediately after Carlos fell?", "is_user": False},
                {"content": "We cleaned up the spill straight away, put down an anti-slip mat, and I called his supervisor on site. First aider came over and checked his knee. We also called the fitting repair forward to today.", "is_user": True},
                {"content": "Would you classify this as a SIF — serious injury or fatality potential?", "is_user": False},
                {"content": "No. It was low severity. The fall was from standing height and there was nothing else in the way. Just an unfortunate slip.", "is_user": True},
                {"content": "Thank you. Slip and fall, hydraulic fluid spill, contractor Carlos Rivera, left knee bruising, low severity, Maintenance Workshop Floor B at 10:55. No SIF. Does that all look right?", "is_user": False},
                {"content": "Yes, that's all correct.", "is_user": True},
            ],
            "witness_accounts": [],
        },
        "flagged": False,
        "flag_reason": None,
        "status": "closed",
        "days_ago": 66,
    },

    # 5. Near Miss — falling object, medium
    {
        "report_json": {
            "basic_info": {
                "incident_type": "Near Miss",
                "datetime": "2025-07-28 15:40",
                "shift": "afternoon",
                "location": "Continuous Caster — Platform Level 2",
                "person_involved": "Sarah Mensah",
                "person_type": "employee",
                "actions_taken": "Area below platform cleared, object recovered, platform inspected, toolbox talk held with shift team within the hour.",
                "severity": "medium",
            },
            "near_miss_data": {
                "sif_case": "No",
                "life_saving_rules": "Working at height — dropped object prevention. Tool not secured with tether; no drop zone established below.",
            },
            "injury_data": {},
            "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "A 1.2 kg adjustable wrench was accidentally dropped from Platform Level 2 of the "
                "Continuous Caster during routine maintenance. The tool fell approximately 6 meters and "
                "landed less than 1 metre from employee Sarah Mensah who was working at ground level. "
                "No injury occurred. The drop zone below the platform had not been barricaded and the "
                "tool had not been tethered. A toolbox talk on dropped-object prevention was held with "
                "the shift team immediately. Tether policy enforcement review in progress."
            ),
            "chat_history": [
                {"content": "Hi, I'm your Safety Investigation Assistant. I'm here to help document what happened. Please tell me about the incident — describe it in your own words.", "is_user": False},
                {"content": "A wrench was dropped from the platform on Level 2 of the continuous caster this afternoon. It landed about a metre away from Sarah who was working at ground level below. Nobody was hit.", "is_user": True},
                {"content": "That's very serious even without an injury. What time did this happen, and roughly how far did the wrench fall?", "is_user": False},
                {"content": "About 3:40 in the afternoon. Platform Level 2 is around 6 metres up, so the wrench dropped the full 6 metres.", "is_user": True},
                {"content": "Do you know the weight of the wrench approximately?", "is_user": False},
                {"content": "It was a 1.2 kilogram adjustable wrench. Big one. If it had hit someone from that height it would have been very bad.", "is_user": True},
                {"content": "Was the wrench tethered, and was there a barricade or drop zone set up below the platform?", "is_user": False},
                {"content": "No tether — there was no lanyard attached to it. And no, the area below wasn't cordoned off. Both of those should have been in place for work at height.", "is_user": True},
                {"content": "What happened immediately after the incident?", "is_user": False},
                {"content": "We cleared everyone from under the platform, recovered the wrench, and inspected the platform for any other unsecured items. Within the hour I ran a toolbox talk with the whole shift on dropped object prevention.", "is_user": True},
                {"content": "Is this a SIF potential case in your view?", "is_user": False},
                {"content": "I'd say no SIF, but only just. If Sarah had been standing one metre to the right it would have been a different conversation entirely.", "is_user": True},
                {"content": "I have what I need. Dropped wrench, 1.2 kg, 6 metre fall, landed 1 metre from Sarah Mensah at Continuous Caster Platform Level 2, 15:40. Medium severity. No tether, no drop zone. Not SIF. Does that look right?", "is_user": False},
                {"content": "Yes, that covers it.", "is_user": True},
            ],
            "witness_accounts": [],
        },
        "flagged": False,
        "flag_reason": None,
        "status": "submitted",
        "days_ago": 38,
    },

    # 6. Personal Injury — eye injury, flagged
    {
        "report_json": {
            "basic_info": {
                "incident_type": "Personal Injuries",
                "datetime": "2025-08-01 09:15",
                "shift": "morning",
                "location": "Pickling Line — Entry Section",
                "person_involved": "Andile Nkosi",
                "person_type": "employee",
                "actions_taken": "Eye wash station used immediately, occupational health nurse assessed, referred to hospital ophthalmology, workstation shut down, PPE log reviewed.",
                "severity": "medium",
            },
            "injury_data": {
                "accident_type": "Splash — chemical",
                "accident_agent": "Hydrochloric acid mist from pickling bath (agitation spike)",
                "injury_type": "Chemical eye irritation — conjunctival redness",
                "injury_agent": "HCl mist contact with unprotected eyes",
                "sif_case": "No",
            },
            "near_miss_data": {},
            "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "Andile Nkosi sustained chemical eye irritation after an agitation spike in Pickling Tank 2 "
                "at the Pickling Line Entry Section produced an acid mist that reached his unprotected eyes. "
                "Andile was wearing safety glasses but not chemical splash goggles as required by the pickling "
                "SOP. Eye wash station was used within 30 seconds; he was assessed by the occupational health "
                "nurse and referred to hospital ophthalmology as a precaution. "
                "No SIF classification. PPE compliance audit for the pickling section initiated."
            ),
            "chat_history": [
                {"content": "Hi, I'm your Safety Investigation Assistant. I'm here to help document what happened. Please tell me about the incident — describe it in your own words.", "is_user": False},
                {"content": "Andile got acid in his eyes this morning at the pickling line. There was an agitation spike in Tank 2 and it threw up a mist. He was right there and got it in both eyes.", "is_user": True},
                {"content": "I'm glad he was close to an eyewash. What time did this happen, and what acid is used in Tank 2?", "is_user": False},
                {"content": "Just after quarter past nine. It's hydrochloric acid, standard pickling bath concentration.", "is_user": True},
                {"content": "Was Andile wearing the correct PPE for that area — specifically chemical splash goggles?", "is_user": False},
                {"content": "That's the problem. He had safety glasses on but not the splash goggles. The SOP for the pickling entry section requires splash goggles, not just glasses. He knew that.", "is_user": True},
                {"content": "How quickly did he get to the eyewash station, and what's the current status of his condition?", "is_user": False},
                {"content": "He was at the eyewash within about 30 seconds — it's right there, he reacted well. The occupational health nurse assessed him and sent him to hospital ophthalmology as a precaution. Last I heard his eyes are red and irritated but no lasting damage is expected.", "is_user": True},
                {"content": "What steps were taken immediately after?", "is_user": False},
                {"content": "Workstation was shut down, I pulled the PPE log for the pickling section to see how widespread the compliance issue is, and we've flagged it for a full audit. Supervisor was notified.", "is_user": True},
                {"content": "Given the chemical involved and the injury to the eyes, is this a SIF case?", "is_user": False},
                {"content": "I don't think so — the concentration wasn't high enough for permanent damage and he responded quickly. But it absolutely could have been worse if the eyewash hadn't been right there.", "is_user": True},
                {"content": "Thank you. Chemical splash injury to Andile Nkosi's eyes, HCl mist from Pickling Tank 2 agitation spike, Pickling Line Entry Section at 09:15. Medium severity, not SIF. PPE non-compliance — safety glasses worn instead of required splash goggles. Does everything look correct?", "is_user": False},
                {"content": "Yes, that's all correct.", "is_user": True},
            ],
            "witness_accounts": [],
        },
        "flagged": True,
        "flag_reason": "PPE non-compliance — splash goggles not worn in acid zone",
        "status": "under_review",
        "days_ago": 22,
    },
]

# ── Additional demo reports (dates are generated relative to "now") ───────────

_GREETING = ("Hi, I'm your Safety Investigation Assistant. I'm here to help document what happened. "
             "Please tell me about the incident — describe it in your own words.")


def _chat(pairs, closing):
    """pairs = [(user_msg, bot_followup), ...]; builds a realistic alternating transcript."""
    msgs = [{"content": _GREETING, "is_user": False}]
    for user_msg, bot_msg in pairs:
        msgs.append({"content": user_msg, "is_user": True})
        msgs.append({"content": bot_msg, "is_user": False})
    msgs[-1] = {"content": closing, "is_user": False}
    msgs.append({"content": "Yes, that's all correct.", "is_user": True})
    return msgs


EXTRA_REPORTS = [
    # 7. Personal Injury — SIF yes, witness account, safety briefing, under review
    {
        "time": "15:15",
        "report_json": {
            "basic_info": {
                "incident_type": "Personal Injuries", "shift": "afternoon",
                "location": "Warehouse C — Loading Dock 2", "person_involved": "Raj Kumar",
                "person_type": "employee",
                "actions_taken": "Work stopped in the area, pedestrian lane cleared, first aid administered, Raj taken to the clinic, supervisor and EHS notified.",
                "severity": "high",
            },
            "injury_data": {
                "accident_type": "Struck by / crushed against object",
                "accident_agent": "Forklift reversing into parked pallet jack, foot trapped against rack leg",
                "injury_type": "Fractured toe (right foot)",
                "injury_agent": "Forklift and pallet jack",
                "sif_case": "Yes",
            },
            "near_miss_data": {}, "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "Forklift operator Raj Kumar fractured a toe on his right foot when his reversing forklift "
                "pushed a parked pallet jack against a rack leg, trapping his foot. The marked pedestrian lane "
                "at Loading Dock 2 was partly blocked by wrapped pallets and no spotter was assigned. First aid "
                "was given on site before Raj was sent to the clinic. A co-worker confirmed the lane was blocked "
                "and the pallet jack was left in the walkway. Classified as SIF potential given the energy involved. "
                "Review focuses on lane discipline, spotter requirements, and parked-equipment controls."
            ),
            "safety_briefing": (
                "Yesterday afternoon at Loading Dock 2, a forklift operator broke a toe when his truck reversed into a "
                "pallet jack that had been left in the pedestrian lane. Wrapped pallets were also blocking part of the walkway "
                "and no spotter was in place. Before you start your shift, check that walkways and pedestrian lanes are clear, "
                "park pallet jacks in their marked bays, and use a spotter whenever your view behind the truck is restricted. "
                "If you see a blocked lane, stop and tell your supervisor."
            ),
            "chat_history": _chat([
                ("Raj Kumar crushed his foot at Loading Dock 2 in Warehouse C yesterday around 3:15pm. His forklift backed into a pallet jack and pinned his foot against a rack leg.",
                 "I'm sorry to hear Raj was hurt. Was the pallet jack in its normal parking position, and was a spotter assisting the reversing movement?"),
                ("No, the jack was sitting in the pedestrian lane, and there was no spotter. The lane was also half blocked by wrapped pallets so everything was squeezed together.",
                 "Thank you. What injury did Raj sustain and what was done immediately afterwards?"),
                ("Fractured toe on the right foot. We stopped work in the area, cleared the lane, gave first aid and sent him to the clinic. Supervisor and EHS were called.",
                 "Would you rate this severity as low, medium, high or critical, and is it a Serious Injury or Fatality potential case?"),
                ("High, and yes, it is SIF potential. A heavier load or a faster reverse and it would have been a crush injury to the leg.",
                 "Understood. I'll record it as a high-severity injury with SIF potential."),
            ], "I have everything I need: Raj Kumar, employee, fractured right toe, struck by a reversing forklift at Warehouse C Loading Dock 2 at 15:15. High severity, SIF potential, blocked pedestrian lane and no spotter. Does that look correct?"),
            "witness_accounts": [{
                "username": "jsmith",
                "account": "I was driving a second forklift about ten metres away. I saw Raj reverse into the pallet jack, which was parked inside the marked pedestrian lane. His right foot was pinned against the rack leg for a few seconds. There was no spotter and the lane was partly blocked by wrapped pallets. I stopped my truck and called the supervisor.",
                "hours_after": 4,
            }],
        },
        "flagged": False, "flag_reason": None, "status": "under_review",
        "review_note": "Lane layout and spotter requirement under review. Interim: pallet jacks must be parked in marked bays only.",
        "reviewed_by": "admin", "days_ago": 1,
    },

    # 8. Near Miss — dropped object from height, SIF, flagged, approved
    {
        "time": "10:30",
        "report_json": {
            "basic_info": {
                "incident_type": "Near Miss", "shift": "morning",
                "location": "Cold Mill — Roll Shop Mezzanine", "person_involved": "Elena Petrova",
                "person_type": "contractor",
                "actions_taken": "Area below barricaded, work at height paused, tool tether audit started, contractor supervisor and EHS informed.",
                "severity": "high",
            },
            "near_miss_data": {
                "sif_case": "Yes",
                "life_saving_rules": "Working at height — dropped object prevention. Untethered 2 kg wrench fell 6 m; no exclusion zone below.",
            },
            "injury_data": {}, "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "A contractor working on the Roll Shop mezzanine dropped an untethered 2 kg wrench from about six metres. "
                "It landed beside Elena Petrova, who was walking through the area below with no exclusion zone in place. "
                "No contact occurred. Classified as a SIF potential dropped-object event. The area was barricaded, work at height "
                "paused, and a tool tethering audit started across contractor crews."
            ),
            "chat_history": _chat([
                ("A wrench fell off the mezzanine in the Cold Mill roll shop this morning and landed right next to Elena Petrova. She's a contractor. It was around 10:30.",
                 "I'm glad Elena wasn't hit. How high was the tool dropped from, and was the area below controlled?"),
                ("About six metres. No barricade, nothing. People walk through there all the time. The wrench wasn't tethered either.",
                 "What did you do straight after the event?"),
                ("We blocked off the area, paused the work above, and told the contractor supervisor and EHS. We've started checking tethers on everyone's tools.",
                 "Was this a SIF potential case, and which life-saving rule applies?"),
                ("Yes, SIF. A 2 kilo steel tool from six metres could kill someone. It's working at height and dropped object prevention.",
                 "Understood. I'll record this as high severity with SIF potential."),
            ], "I have a full picture: near miss at Cold Mill Roll Shop Mezzanine, 10:30, a 2 kg untethered wrench fell six metres beside a contractor. High severity, SIF potential, dropped-object prevention. Does that look right?"),
            "witness_accounts": [],
        },
        "flagged": True, "flag_reason": "SIF potential — dropped object from height",
        "status": "approved",
        "review_note": "Approved. Tool tethering mandatory above 2 m for all contractor crews; exclusion zones required below.",
        "reviewed_by": "admin", "days_ago": 9,
    },

    # 9. Equipment Damage — forklift vs racking, submitted
    {
        "time": "07:50",
        "report_json": {
            "basic_info": {
                "incident_type": "Equipment Damage", "shift": "morning",
                "location": "Warehouse B — Aisle 4 Racking", "person_involved": "Tomás Alvarez",
                "person_type": "employee",
                "actions_taken": "Aisle closed, load removed from damaged bay, racking inspector called, forklift taken out for inspection.",
                "severity": "medium",
            },
            "equipment_damage_data": {
                "damage_amount": "~$6,500 USD (upright replacement, stock loss, 1 day aisle closure)",
                "activity_type": "Putaway of palletised stock",
                "incident_activity": "Forklift placing a pallet at the second beam level",
                "incident_agent": "Racking upright struck by forklift mast — upright buckled, beam displaced",
            },
            "injury_data": {}, "near_miss_data": {},
        },
        "context_document": {
            "ai_summary": (
                "While placing a pallet at the second beam level in Warehouse B Aisle 4, forklift operator Tomás Alvarez "
                "struck a racking upright with the mast. The upright buckled and a beam shifted, damaging stock below. "
                "No injuries; the aisle was closed and a racking inspector called. Estimated cost is about $6,500. "
                "Possible contributing factors are tight aisle clearance and missing upright protectors."
            ),
            "chat_history": _chat([
                ("I clipped a racking upright in Warehouse B aisle 4 around ten to eight this morning while putting a pallet up at the second level. The upright bent and a beam moved.",
                 "Was anyone nearby, and was anyone hurt?"),
                ("Nobody hurt. A couple of people were in the next aisle. A few boxes came down but nobody was underneath.",
                 "What actions were taken, and what is the estimated cost?"),
                ("Closed the aisle, took the load off, and called the racking inspector. The forklift is getting checked too. Maintenance says maybe 6,500 dollars with replacement and lost stock.",
                 "Was there anything that contributed, like clearance or upright guards?"),
                ("The aisle is tight and that upright had no protector on it. We've asked for guards on all the end uprights.",
                 "Understood. I'll record it as medium severity equipment damage."),
            ], "I have everything: equipment damage at Warehouse B Aisle 4 at 07:50, forklift mast struck an upright, about $6,500, no injuries. Does that look correct?"),
            "witness_accounts": [],
        },
        "flagged": False, "flag_reason": None, "status": "submitted", "days_ago": 2,
    },

    # 10. Personal Injury — minor laceration, closed
    {
        "time": "13:05",
        "report_json": {
            "basic_info": {
                "incident_type": "Personal Injuries", "shift": "afternoon",
                "location": "Packaging Line 2", "person_involved": "Grace Nwosu",
                "person_type": "employee",
                "actions_taken": "First aid applied on site, wound cleaned and dressed, returned to light duties, utility knife replaced with safety cutter.",
                "severity": "low",
            },
            "injury_data": {
                "accident_type": "Cut by sharp object",
                "accident_agent": "Fixed-blade utility knife while opening strapping",
                "injury_type": "Minor laceration — left thumb",
                "injury_agent": "Utility knife",
                "sif_case": "No",
            },
            "near_miss_data": {}, "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "Grace Nwosu received a minor laceration to her left thumb while cutting strapping with a fixed-blade utility knife "
                "on Packaging Line 2. First aid was administered on site and Grace returned to light duties. The fixed-blade knives "
                "were replaced with self-retracting safety cutters across the line. No SIF potential. Case closed."
            ),
            "chat_history": _chat([
                ("Grace cut her thumb with a utility knife on Packaging Line 2 around five past one. It was while she was cutting the strapping off a pallet.",
                 "I'm sorry to hear that. How serious is the cut and what first aid was given?"),
                ("Fairly small. First aid cleaned and dressed it on site. She's back on light duties.",
                 "Was the knife a safety design, and was she wearing cut-resistant gloves?"),
                ("It was a fixed blade. Gloves were on but the blade caught the thumb gap. We've swapped all the knives on the line for self-retracting cutters.",
                 "Thank you. I'll log this as a low-severity injury, not SIF."),
            ], "I have everything: Grace Nwosu, minor left-thumb laceration, Packaging Line 2 at 13:05, low severity, not SIF, safety cutters introduced. Does that look correct?"),
            "witness_accounts": [],
        },
        "flagged": False, "flag_reason": None, "status": "closed",
        "review_note": "Closed. Corrective action complete: self-retracting cutters issued to all line operators.",
        "reviewed_by": "admin", "days_ago": 20,
    },
]


# ── Capability showcase ───────────────────────────────────────────────────────
# Together the baseline reports demo: all 3 incident types, every review status (incl. needs_more_info),
# SIF + flagging, witness accounts AND a pending nomination, AI summary / safety briefing / smart-mode
# narrative, similar-incident panels (repeat hazards share location + type), an admin edit trail, and
# vision threads (resolved with amendments + secondary hazard, and an open photo request).

EXTRA_REPORTS += [
    # 11. Near Miss — repeat guarding hazard (similar to #1), needs_more_info, pending witness, smart narrative
    {
        "time": "07:50",
        "report_json": {
            "basic_info": {
                "incident_type": "Near Miss", "shift": "morning",
                "location": "Hot Rolling Mill — Bay 3", "person_involved": "Tomasz Wrona",
                "person_type": "employee",
                "actions_taken": "Operator stepped back before contact, runout table stopped, supervisor informed, temporary barrier placed over the open roller section.",
                "severity": "medium",
            },
            "near_miss_data": {
                "sif_case": "No",
                "life_saving_rules": "Machine guarding — unguarded hot roller section still open after an earlier burn injury.",
            },
            "injury_data": {}, "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "Tomasz Wrona nearly touched the same unguarded runout table roller section in Hot Rolling Mill Bay 3 that "
                "caused a burn injury weeks earlier. He stepped back in time and the table was stopped. A temporary barrier was "
                "placed. The review flags this as a repeat of an earlier guarding failure and asks for the status of the "
                "permanent guard work order."
            ),
            "narrative": (
                "At about 07:50 on the morning shift Tomasz Wrona was clearing scale from the Bay 3 runout table when he reached "
                "toward a roller that had no guard fitted. He felt the radiant heat and pulled back before contact. The table was "
                "stopped and the supervisor informed. The same section had no guard when James Thornton was burned earlier; "
                "the permanent guard has still not been installed."
            ),
            "chat_history": _chat([
                ("Tomasz almost touched the hot roller in Bay 3 again this morning, around ten to eight. It's the same section where James got burned. Still no guard.",
                 "That is concerning given the earlier injury. Did Tomasz make contact, and how was it stopped?"),
                ("No contact. He felt the heat and pulled his hand back. We stopped the table and I put a temporary barrier over the gap.",
                 "Was the permanent guard work order ever completed, and do you consider this a SIF potential?"),
                ("Not as far as I know, I haven't seen it closed out. Not SIF, medium severity, but it's a repeat.",
                 "Understood. I'll record it as a medium-severity near miss linked to the earlier guarding failure."),
            ], "I have everything: near miss, Hot Rolling Mill Bay 3, 07:50, an unguarded roller nearly touched by Tomasz Wrona, medium severity, not SIF. Does that look correct?"),
            "witness_accounts": [],
        },
        "pending_witnesses": ["jay"],
        "flagged": False, "flag_reason": None, "status": "needs_more_info",
        "review_note": "Please confirm whether the permanent guard work order from the earlier burn incident was ever closed, and attach its number.",
        "reviewed_by": "admin", "days_ago": 4,
    },

    # 12. Personal Injury — SIF, vision thread resolved with amendment + secondary hazard, admin edit trail
    {
        "time": "11:40",
        "report_json": {
            "basic_info": {
                "incident_type": "Personal Injuries", "shift": "morning",
                "location": "Cold Mill — Entry Section", "person_involved": "Priya Nair",
                "person_type": "employee",
                "actions_taken": "Line emergency-stopped, hand released by maintenance, first aid on site, ambulance called, area locked out and tagged.",
                "severity": "high",
            },
            "injury_data": {
                "accident_type": "Caught in or between moving parts",
                "accident_agent": "Entry strip guide nip point",
                "injury_type": "Crush injury — right hand",
                "injury_agent": "Roller nip point",
                "sif_case": "Yes",
            },
            "near_miss_data": {}, "equipment_damage_data": {},
        },
        "context_document": {
            "ai_summary": (
                "Priya Nair's right hand was drawn into the nip point of the strip guide at the Cold Mill entry section while "
                "she cleared a misfeed. The line was emergency-stopped and maintenance released her hand; an ambulance took her "
                "to hospital. Classified SIF potential. A follow-up photo review showed the fixed guard had been removed and the "
                "pull-cord stop was obstructed, which the reporter confirmed, raising severity to high."
            ),
            "safety_briefing": (
                "Yesterday at the Cold Mill entry section a worker's hand was caught in a roller nip point while clearing a misfeed. "
                "The fixed guard had been taken off and the emergency pull-cord was blocked by a pallet. Before you clear a jam, "
                "stop the line and lock it out, never reach into moving rollers, and keep pull-cords clear. Report any removed guard immediately."
            ),
            "chat_history": _chat([
                ("Priya Nair got her right hand caught in the entry strip guide at the Cold Mill about 11:40 this morning. She was clearing a misfeed with the line running.",
                 "I'm very sorry. Was the line stopped and how badly is she hurt?"),
                ("We hit the e-stop, maintenance freed her hand, and an ambulance took her to hospital. It looks like a crush injury.",
                 "Was a guard in place and was the line locked out before she reached in?"),
                ("The guard was off and no, it wasn't locked out. This is definitely SIF potential, I'd rate it high.",
                 "Understood. I'll record it as high severity with SIF potential."),
            ], "I have everything: Priya Nair, employee, crush injury to right hand at the Cold Mill Entry Section, 11:40, high severity, SIF potential. Does that look correct?"),
            "witness_accounts": [{
                "username": "jsmith",
                "account": "I was at the next station. I heard Priya shout, saw the strip jam and ran to the e-stop. The fixed guard was leaning against the wall and a pallet was in front of the pull-cord, so I had to reach over it.",
                "hours_after": 3,
            }],
        },
        "vision_thread": {
            "status": "resolved", "resolution": "corrected",
            "resolution_note": "Yes, the guard was off and the pull-cord was blocked. Please raise the severity.",
            "full_observations": [
                {"type": "unreported_hazard", "severity": "critical",
                 "observation": "Fixed guard removed and leaning against a wall near the nip point",
                 "detail": "Guard visible against the wall; nip point fully exposed."},
                {"type": "unreported_hazard", "severity": "high",
                 "observation": "Emergency pull-cord obstructed by a pallet",
                 "detail": "A pallet sits across the cord run, delaying access to the stop."},
                {"type": "context", "severity": "low", "observation": "Floor is dry and well lit", "detail": ""},
            ],
            "priority_observation": {"type": "unreported_hazard", "severity": "critical",
                                     "observation": "Fixed guard removed and leaning against a wall near the nip point",
                                     "detail": "Guard visible against the wall; nip point fully exposed."},
            "conversation": [
                ("agent", "Thanks for the photo. I can see what looks like the fixed guard leaning against the wall, and a pallet in front of the pull-cord. Was the guard off when Priya was hurt?"),
                ("reporter", "Yes, the guard was off and the pull-cord was blocked. Please raise the severity."),
                ("agent", "Understood. I've raised the severity to high and flagged both hazards to the supervisor."),
            ],
            "amendments": [{"field": "severity", "section": "basic_info", "old_value": "medium", "new_value": "high",
                            "reason": "Reporter confirmed removed guard and blocked pull-cord"}],
            "secondary_flags": [
                {"observation": "Fixed guard removed from nip point", "severity": "critical", "supervisor_notified": True},
                {"observation": "Emergency pull-cord obstructed by pallet", "severity": "high", "supervisor_notified": True},
            ],
        },
        "last_modified": ("admin", "EHS Manager"),
        "flagged": True, "flag_reason": "SIF potential — nip point guard removed, e-stop obstructed",
        "status": "under_review", "days_ago": 1,
    },

    # 13. Equipment Damage — repeat of #3 pattern, flagged, open photo request, submitted
    {
        "time": "04:25",
        "report_json": {
            "basic_info": {
                "incident_type": "Equipment Damage", "shift": "night",
                "location": "Melt Shop — Crane Bay 1", "person_involved": "Luis Ortega",
                "person_type": "employee",
                "actions_taken": "Hoist stopped, ladle lowered to a safe position, bay cleared, maintenance and safety officer called, crane tagged out of service.",
                "severity": "high",
            },
            "equipment_damage_data": {
                "damage_amount": "~$42,000 USD (hoist brake assembly + 9 hours furnace delay)",
                "activity_type": "Ladle lift",
                "incident_activity": "Overhead crane lifting a full ladle",
                "incident_agent": "Hoist brake — worn pads, load drifted 40 cm before the secondary brake held",
            },
            "injury_data": {}, "near_miss_data": {},
        },
        "context_document": {
            "ai_summary": (
                "During a night-shift ladle lift in Melt Shop Crane Bay 1, the hoist brake allowed the load to drift about 40 cm "
                "before the secondary brake held. Luis Ortega lowered the ladle safely and the crane was tagged out. Estimated "
                "damage and downtime is about $42,000. This is the second crane-bay equipment event in the Melt Shop this quarter, "
                "following the earlier wire-rope failure, which points at the inspection interval."
            ),
            "chat_history": _chat([
                ("The hoist brake on Crane 1 in the melt shop let a full ladle drift this morning about 4:25. Luis Ortega was on it.",
                 "That's serious. How far did the load move and was anyone below it?"),
                ("About forty centimetres before the second brake caught it. The bay was clear, nobody underneath. He lowered it carefully and we tagged the crane out.",
                 "What is the estimated cost and downtime?"),
                ("Maintenance says around 42 thousand with the brake assembly and nine hours of furnace delay. High severity.",
                 "Understood. I'll record it as high-severity equipment damage."),
            ], "I have everything: Luis Ortega, Melt Shop Crane Bay 1, 04:25, hoist brake drift on a full ladle, about $42,000, high severity. Does that look correct?"),
            "witness_accounts": [],
        },
        "vision_thread": {
            "status": "open", "resolution": "pending", "resolution_note": None,
            "full_observations": [], "priority_observation": None,
            "conversation": [
                ("agent", "A photo of the worn brake pads and the surrounding hoist area would help the investigation. Could you upload one when it is safe to do so?"),
            ],
            "amendments": [], "secondary_flags": [],
        },
        "last_modified": None,
        "flagged": True, "flag_reason": "High-severity equipment failure — repeat crane bay event",
        "status": "submitted", "days_ago": 0,
    },
]

# Enrich older samples so briefings, an edit trail and a reviewer note show up across several reports
SAMPLE_REPORTS[1]["context_document"]["safety_briefing"] = (
    "Yesterday in Warehouse C Aisle 7 a pedestrian nearly walked into the path of a moving forklift because the corner mirror was fogged "
    "and the walkway was not clearly segregated. Before you walk any aisle, stop at junctions, make eye contact with drivers, and report "
    "damaged or fogged mirrors straight away. Drivers: slow down and sound the horn at blind corners."
)
SAMPLE_REPORTS[1]["review_note"] = "Approved. Mirror replaced; pedestrian routing review scheduled; operator briefed."
SAMPLE_REPORTS[2]["review_note"] = "Approved. Wire rope inspection interval moved to every 14 days for all Melt Shop cranes."
EXTRA_REPORTS[1]["context_document"]["safety_briefing"] = (
    "Last week a contractor dropped an untethered wrench from the Cold Mill roll shop mezzanine. Before working at height, "
    "tether every tool, set up an exclusion zone below, and never walk under live overhead work."
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_incident(dt: datetime) -> str:
    """Same human format the chatbot now stores, e.g. 'November 17, 2026 at 3:15 PM'."""
    return dt.strftime("%B %d, %Y at %I:%M %p").replace(" 0", " ")


def _prepare(sample: dict, now: datetime) -> tuple[dict, datetime]:
    """Make dates consistent: incident happens the day before 'days_ago', report created at days_ago."""
    sample = copy.deepcopy(sample)
    created_at = now - timedelta(days=sample["days_ago"])
    basic = sample["report_json"]["basic_info"]
    hhmm = sample.get("time") or basic["datetime"].split(" ")[-1]
    hour, minute = (int(x) for x in hhmm.split(":"))
    incident_dt = (created_at - timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    basic["datetime"] = _fmt_incident(incident_dt)

    day_month = incident_dt.strftime("%d %B").lstrip("0")
    ctx = sample["context_document"]
    for m in ctx.get("chat_history", []):
        m["content"] = re.sub(
            r"\bon \d{1,2} (January|February|March|April|May|June|July|August|September|October|November|December)\b",
            f"on {day_month}", m["content"])

    nominations = []
    for w in ctx.get("witness_accounts", []):
        submitted = created_at + timedelta(hours=w.pop("hours_after", 2))
        w["submitted_at"] = submitted.isoformat()
        nominations.append({"username": w["username"], "status": "submitted",
                            "nominated_at": (created_at + timedelta(minutes=30)).isoformat(),
                            "submitted_at": submitted.isoformat()})
    for username in sample.get("pending_witnesses", []):
        nominations.append({"username": username, "status": "pending",
                            "nominated_at": (created_at + timedelta(hours=1)).isoformat(), "submitted_at": None})
    sample["_nominations"] = nominations or None
    return sample, created_at


def _purge_baseline(db) -> int:
    """Remove every baseline report plus the Qdrant points, vision threads and notifications tied to it."""
    ids = [r.id for r in db.query(IncidentReport).filter(IncidentReport.is_baseline == True).all()]
    if not ids:
        return 0
    try:
        delete_points([i + 1_000_000 for i in ids])
    except Exception as e:
        print(f"[seed] WARN: could not delete Qdrant points: {e}")
    db.query(VisionThread).filter(VisionThread.report_id.in_(ids)).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.report_id.in_(ids)).delete(synchronize_session=False)
    db.query(IncidentReport).filter(IncidentReport.id.in_(ids)).delete(synchronize_session=False)
    db.commit()
    return len(ids)


async def seed(force: bool = False):
    db = SessionLocal()

    try:
        coder = db.query(User).filter(User.username == "Code").first()
        if not coder:
            print("[seed] ERROR: Coder account not found. Start the backend once first to seed the Code user.")
            return

        existing_count = db.query(IncidentReport).filter(IncidentReport.is_baseline == True).count()
        if existing_count > 0 and not force:
            print(f"[seed] {existing_count} baseline report(s) already exist. Use --force to re-seed.")
            return

        if force and existing_count > 0:
            removed = _purge_baseline(db)
            print(f"[seed] Purged {removed} existing baseline report(s) with their Qdrant points, vision threads and notifications.")

        ensure_collection_exists()

        now = datetime.utcnow()
        created = []

        # Oldest first so ids ascend chronologically
        samples = sorted(SAMPLE_REPORTS + EXTRA_REPORTS, key=lambda s: -s["days_ago"])
        for raw in samples:
            sample, created_at = _prepare(raw, now)
            reviewed = sample["status"] in ("under_review", "approved", "closed")
            report = IncidentReport(
                user_id=coder.id,
                creator_name="Code",
                creator_job_title="Safety Coder",
                report_json=sample["report_json"],
                context_document=sample["context_document"],
                flagged=sample["flagged"],
                flag_reason=sample["flag_reason"],
                status=sample["status"],
                review_note=sample.get("review_note"),
                reviewed_by=sample.get("reviewed_by", "admin") if reviewed else None,
                reviewed_at=(created_at + timedelta(hours=6)) if reviewed else None,
                witness_nominations=sample["_nominations"],
                is_baseline=True,
                sandbox_id=None,
                created_at=created_at,
                last_modified_at=created_at,
                last_modified_name=(sample.get("last_modified") or (None, None))[0],
                last_modified_job=(sample.get("last_modified") or (None, None))[1],
            )
            db.add(report)
            db.flush()  # get the id

            vt = sample.get("vision_thread")
            if vt:
                def _ts(minutes):
                    return (created_at + timedelta(minutes=minutes)).isoformat()
                db.add(VisionThread(
                    report_id=report.id,
                    trigger_context="post_submission",
                    triggered_by_user_id=coder.id,
                    image_paths=[],
                    quality_ok=True if vt["status"] == "resolved" else None,
                    full_observations=vt["full_observations"],
                    priority_observation=vt["priority_observation"],
                    conversation=[{"role": r, "content": c, "timestamp": _ts(5 + 3 * i)}
                                  for i, (r, c) in enumerate(vt["conversation"])],
                    resolution=vt["resolution"],
                    resolution_note=vt["resolution_note"],
                    amendments=[{**a, "timestamp": _ts(20)} for a in vt["amendments"]],
                    secondary_flags=[{**f, "confirmed_by_user_id": coder.id, "timestamp": _ts(20)} for f in vt["secondary_flags"]],
                    status=vt["status"],
                    created_at=created_at, updated_at=created_at,
                ))

            basic = sample["report_json"]["basic_info"]
            await upsert_incident(
                point_id=report.id + 1_000_000,
                report=sample["report_json"],
                incident_type=basic["incident_type"],
                source="submitted",
                source_id=f"report-{report.id}",
                source_file="chatbot",
                actions_taken=basic.get("actions_taken", ""),
                severity=basic.get("severity", ""),
                location=basic.get("location", ""),
                datetime_str=basic.get("datetime", ""),
                is_baseline=True,
                sandbox_id=None,
            )

            # Same similar-incident lookup the chatbot runs on submit, so the panel is populated
            try:
                similar = await find_similar(sample["report_json"], basic["incident_type"], db, current_user=coder, sandbox_id=None)
                report.similar_incidents = similar if similar else None
            except Exception as e:
                print(f"[seed] WARN: similarity lookup failed for #{report.id}: {e}")

            created.append(report.id)
            print(f"[seed] Created report #{report.id} — {basic['incident_type']} — {basic['location']} — {basic['datetime']}")

        db.commit()
        print(f"\n[seed] Done. {len(created)} baseline reports created: {created}")
        print("[seed] Refresh the dashboard — you should see them immediately.")

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Wipe and re-seed all baseline reports")
    args = parser.parse_args()
    asyncio.run(seed(force=args.force))
