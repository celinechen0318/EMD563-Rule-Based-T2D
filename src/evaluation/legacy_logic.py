"""Archived baseline logic used ONLY for retrospective old-versus-new comparison.

This historical algorithm is not part of the patient-facing revised core engine
and must not be used as clinical advice or a live notification policy.
"""

def analyze_health_status(latest_reading, user_profile):
    """
    Core Logic Engine (ADA 2026 + Pilot Requirements)
    Input: Latest reading (dict), User profile (dict)
    Output: List of intervention alerts
    """
    alerts = []

    # 1. Extract Data
    glucose = latest_reading['glucose_level']
    insulin = latest_reading.get('insulin_level', 0) # Handle missing data safely
    bp_sys = latest_reading['bp_systolic']
    meal_tag = latest_reading['meal_tag']
    meds = latest_reading['medication_taken']
    activity = latest_reading['activity_notes']

    # Extract User Risk Profile
    bmi = user_profile.get('bmi', 24.0)
    fam_hist = user_profile.get('family_history', 'No')

    # Extract Personalized Targets (Default to Standard if missing)
    target_fasting = user_profile.get('target_fasting_max', 130)
    target_postmeal = user_profile.get('target_postmeal_max', 180)
    target_bp = user_profile.get('target_bp_systolic', 130)
    health_status = user_profile.get('health_status', 'Standard')

    # RULE 1: Safety First (Hypoglycemia)
    # For Complex/Poor Health, threshold is higher (90) to prevent falls
    hypo_limit = 90 if health_status in ['Complex', 'PoorHealth'] else 70

    if glucose < hypo_limit:
        return [{
            "level": "CRITICAL",
            "title": " Hypoglycemia Alert",
            "message": f"Critical Low ({int(glucose)} mg/dL). Risk of fall/confusion. Consume 15g fast-acting carbs immediately."
        }]

    # RULE 2: Medication Adherence (Gamified)
    if meds == 'No' or meds == 'Missed':
        alerts.append({
            "level": "WARNING",
            "title": "Streak Risk",
            "message": "You missed your meds! This affects your daily streak. Please check your schedule."
        })

    # RULE 3: Glucose & Lifestyle
    # Determine Limit based on meal tag
    limit = target_fasting if "Before" in meal_tag else target_postmeal

    if glucose > limit:
        # Sub-logic: High Glucose + Sedentary
        if activity == 'Sedentary':
            alerts.append({
                "level": "SUGGESTION",
                "title": "XP Opportunity",
                "message": f"Glucose is slightly high ({int(glucose)}). A 15-min walk now will earn you extra Health XP!"
            })
        else:
             alerts.append({
                "level": "WARNING",
                "title": "High Glucose",
                "message": f"Value ({int(glucose)}) is above target ({limit}). Monitor closely."
            })

    # RULE 4: BMI & Weight Management (Prof's Request)
    # Only trigger if BMI is high (Obesity)
    if bmi > 30.0:
        alerts.append({
            "level": "INFO",
            "title": "⚖️ Weight Goal",
            "message": f"Your BMI is {bmi}. Small dietary changes can help improve insulin sensitivity."
        })

    # RULE 5: Insulin Resistance Check (Prof's Request)
    # Simple threshold logic for Pilot
    if insulin > 25.0:
        alerts.append({
            "level": "INFO",
            "title": "Insulin Resistance",
            "message": "Insulin levels are elevated. This suggests resistance. Consistent exercise is key."
        })

    # RULE 6: Family History (Genetic Factor)
    # If high glucose AND family history, give stronger warning
    if glucose > 200 and fam_hist == 'Yes':
        alerts.append({
            "level": "WARNING",
            "title": "Genetic Factor",
            "message": "Due to family history, persistent highs require stricter control. Please contact your provider."
        })

    return alerts
