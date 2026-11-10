"""EMD 563 research demo, v2 — a clearer patient view of the *same* verified engine.

Run: python -m streamlit run app.py
Read-only, 100% synthetic research prototype. Not intended for clinical use.
"""
from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from src.core import classify_health, render
from src.core.guidelines import bp_goal, glucose_goal
from src.demo.presentation import (SHORT_POLICY_LABELS, guided_reading_id,
                                   message_heading, message_style)
from src.demo.research_data import (load_policy_results, load_research_data,
                                     load_sensitivity_results)

st.set_page_config(page_title='EMD 563 | Digital Diabetes Intervention',
                   page_icon='🩺', layout='wide', initial_sidebar_state='expanded')

# Presentation styles only; all clinical outputs are still passed through render().
st.markdown('''
<style>
.block-container {max-width: 1180px; padding-top: 2.0rem; padding-bottom: 2.5rem;}
h1, h2, h3 {letter-spacing: -.018em;}
[data-testid="stMetric"] {padding: .55rem .15rem .55rem .15rem;}
[data-testid="stMetricValue"] {font-size: 1.7rem;}
.patient-message {border-radius: 13px; border: 1px solid #d6e1ec;
                  padding: 1.2rem 1.35rem; margin: .7rem 0 .9rem;
                  background: #f1f6fd; color: #173455;}
.patient-message.bp {background: #fff8ed; border-color: #eeddbb; color: #513b1a;}
.patient-message.safety {background: #fff1f0; border-color: #edc6c3; color: #7d2527;}
.patient-message .eyebrow {font-size: .78rem; font-weight: 700; text-transform: uppercase;
                          letter-spacing: .065em; margin-bottom: .7rem;}
.patient-message .body {font-size: 1.35rem; font-weight: 580; line-height: 1.5;
                        letter-spacing: -.012em; overflow-wrap: anywhere;}
.story-note {border-left: 3px solid #4e7db3; padding: .4rem 0 .4rem 1rem;
             margin: .6rem 0 1.3rem; color: #4e5b69; font-size: .94rem;}
@media (max-width: 720px) {
  .block-container {padding-top: 1rem;}
  .patient-message .body {font-size: 1.12rem;}
}
</style>
''', unsafe_allow_html=True)

SCENARIO_NAMES = {
    'hypo_plus_missed': 'Low glucose + missed medication',
    'confusion_plus_low': 'Confusion + very low glucose (age 85)',
    'marked_high_sedentary': 'Markedly high glucose + sedentary (age 72)',
    'above_target_plus_high_bp': 'Above-target glucose + high BP (age 77)',
    'below_target_not_hypo': 'Below individual target, not hypoglycemia (age 82)',
    'missing_glucose': 'Missing glucose measurement (age 86)',
    'repeat_bp_am': 'Elevated BP · morning measurement (age 87)',
    'repeat_bp_pm': 'Elevated BP · repeat afternoon measurement (age 87)',
}
POLICY_NAMES = {
    'A_original': 'A · Original 24-hour cooldown',
    'B_72h': 'B · 72-hour cooldown',
    'C_pattern': 'C · Episode-based policy',
}


def value_or_dash(value, suffix=''):
    return 'Not recorded' if value is None else f'{value}{suffix}'


def target_text(profile, reading):
    group = classify_health(profile)
    if reading.timing is None:
        return 'Meal timing missing; target not evaluated', False
    goal = glucose_goal(group, reading.timing)
    if goal.low is None:
        range_string = f'< {goal.high}' if not goal.upper_inclusive else f'≤ {goal.high}'
        range_string += ' mg/dL'
    else:
        range_string = f'{goal.low}–{goal.high} mg/dL'
    return range_string, goal.is_assumption


def display_patient_message(decision):
    # The literal text is the engine's verified message, not a new UI-authored action.
    text = escape(render(decision)).replace('\n', '<br>')
    heading = escape(message_heading(decision))
    theme = message_style(decision)
    st.markdown(
        f'<div class="patient-message {theme}" role="note">'
        f'<div class="eyebrow">{heading}</div>'
        f'<div class="body">{text}</div>'
        '</div>', unsafe_allow_html=True)


def patient_page():
    data = load_research_data()
    st.subheader('From health data to one clear next step')
    st.markdown('**The patient view shows the final messages.** The researcher view below '
                'explains exactly which rules produced them.')

    mode = st.radio(
        'Choose a demonstration',
        ('Guided older-adult example', 'Predefined study scenarios',
         'Browse all synthetic patients'),
        horizontal=True,
    )
    if mode == 'Guided older-adult example':
        reading_id = guided_reading_id(data)
        st.markdown('<div class="story-note">Start here: an existing synthetic reading '
                    'from an <strong>83-year-old</strong> patient in the '
                    '<strong>complex health-status group</strong>. The system uses '
                    'individualized targets to turn the reading into a conditional, '
                    'plain-language prompt.</div>', unsafe_allow_html=True)
    elif mode == 'Predefined study scenarios':
        names = tuple(k for k in SCENARIO_NAMES if k in data.scenario_readings)
        # Default to an older-adult safety example rather than the younger comparator.
        preferred = 'confusion_plus_low'
        selected = st.selectbox('Choose an illustrative test case', names,
                                index=names.index(preferred),
                                format_func=lambda k: SCENARIO_NAMES[k])
        reading_id = data.scenario_readings[selected]
        st.caption('These eight edge cases were deliberately inserted into the frozen cohort; '
                   'the labels are not independent clinical ground truth.')
    else:
        # Older patients first, while leaving all 30 profiles (including comparisons) accessible.
        patient_ids = sorted(data.profiles, key=lambda pid:
                             (data.profiles[pid].age < 65, pid))
        patient_id = st.selectbox('Synthetic patient', patient_ids,
                                 format_func=lambda pid: (
                                     f'{pid} · age {data.profiles[pid].age} · '
                                     f'{classify_health(data.profiles[pid]).replace("_", " ").title()}'))
        reading_ids = data.patient_readings[patient_id]
        reading_id = st.selectbox('Existing reading from this patient', reading_ids,
                                 format_func=lambda rid: (
                                     f'{data.readings[rid].timestamp:%b %d, %I:%M %p} · '
                                     f'{data.readings[rid].timing or "timing unavailable"} · '
                                     f'glucose {value_or_dash(data.readings[rid].glucose_mg_dl)}'))

    reading = data.readings[reading_id]
    profile = data.profiles[reading.patient_id]
    decisions = data.decisions[reading_id].decisions
    group = classify_health(profile)
    bp_sys, bp_dia, _ = bp_goal(group)
    goal, is_assumption = target_text(profile, reading)
    pushed = [d for d in decisions if d.status == 'pushed']
    suppressed = [d for d in decisions if d.status == 'suppressed']

    st.divider()
    st.caption('01  /  THE SELECTED PATIENT')
    st.markdown(f'### Synthetic patient · Age {profile.age}')
    st.caption(f'**{group.replace("_", " ").title()}** health-status group · '
               f'{reading.timestamp:%B %d, %Y at %I:%M %p} · '
               f'ID {profile.patient_id}')
    a, b, c, d = st.columns(4)
    a.metric('Glucose', value_or_dash(reading.glucose_mg_dl, ' mg/dL'))
    b.metric('Blood pressure',
             f'{reading.bp_systolic}/{reading.bp_diastolic} mmHg'
             if reading.bp_systolic is not None and reading.bp_diastolic is not None
             else 'Not measured')
    c.metric('Medication report', reading.medication.title())
    d.metric('Activity', reading.activity.title())

    st.divider()
    st.caption('02  /  THE PATIENT VIEW')
    st.markdown('### What the patient sees')
    st.caption('Larger, simpler wording with no rule IDs. The message text is exactly '
               'the audited core-engine output, not a language-model rewrite.')
    if not pushed:
        st.info('No message was sent for this simulated reading. This does not mean the '
                'patient is clinically healthy.')
    for decision in pushed:
        display_patient_message(decision)
    st.caption('Research prototype only. These texts have not been clinically or '
               'usability-validated for patients.')

    st.divider()
    st.caption('03  /  THE RESEARCHER VIEW')
    st.markdown('### Why did the system show this?')
    if suppressed:
        explained = '; '.join(f'{d.rule_id} was suppressed by {d.suppressed_by}'
                              for d in suppressed if d.suppressed_by)
        if explained:
            st.markdown(f'**Priority in action:** {explained}. Those messages were '
                        'not shown to the simulated patient.')
    else:
        st.caption('This reading has no safety-priority suppression. '
                   'The rule trace is still available below.')

    with st.expander('Individualized targets and input context'):
        st.write(f'**Programmed glucose target ({reading.timing or "timing unknown"}):** {goal}')
        st.write(f'**Programmed BP target:** below {bp_sys}/{bp_dia} mmHg')
        if is_assumption:
            st.caption('The displayed postmeal or bedtime glucose target is an explicit '
                       'research assumption, not an ADA Table 13.2 target.')
        st.write(f'**BMI:** {value_or_dash(profile.bmi)} · '
                 f'**Family history recorded:** {value_or_dash(profile.family_history)}')
        st.write(f'**Symptoms:** {", ".join(sorted(reading.symptoms)) or "none recorded"}')
        st.caption(f'Synthetic activity-eligibility flag: {value_or_dash(profile.activity_cleared)}. '
                   'This flag is not evidence of clinician exercise clearance.')

    with st.expander('Full rule trace: pushed / suppressed / logged'):
        if decisions:
            table = pd.DataFrame([{
                'Rule': d.rule_id, 'Status': d.status,
                'Reason': d.reason_code or '—', 'Suppressed by': d.suppressed_by or '—',
                'Evidence / assumption': d.evidence,
            } for d in decisions])
            st.dataframe(table, use_container_width=True, hide_index=True)
        else:
            st.caption('No rule triggered for this reading.')
        st.caption('Only pushed decisions become patient-facing messages. Suppressed '
                   'and logged decisions remain in the audit trace.')

    with st.expander('30-day synthetic glucose history'):
        series = [data.readings[rid] for rid in data.patient_readings[profile.patient_id]]
        chart = pd.DataFrame([{'Time': r.timestamp, 'Glucose (mg/dL)': r.glucose_mg_dl}
                              for r in series]).set_index('Time')
        st.line_chart(chart)
        st.caption('Generated and injected values are artificial; this is not a '
                   'clinical monitoring record.')


def results_page():
    st.subheader('Blood-pressure notification strategies')
    st.markdown('How often should a rule-based system send routine reminders? '
                'This **offline simulation** compares three delivery strategies '
                'using the same synthetic BP measurements.')
    st.caption('Policy A is the revised engine baseline. Policies B and C were '
               'shadow replays only; they were **not deployed** in the patient-facing engine.')
    rows = load_policy_results()
    orig = rows[0]['bp_pushes']
    st.divider()
    x, y, z = st.columns(3)
    x.metric('Synthetic patients', '30')
    y.metric('BP measurements', f"{rows[0]['bp_measurements']:,}")
    z.metric('Algorithm-defined BP episodes', rows[0]['bp_episodes'])

    st.markdown('### Notification volume over 30 days')
    chart = pd.DataFrame([{
        'Policy': SHORT_POLICY_LABELS[r['policy']],
        'Notifications': r['bp_pushes'],
    } for r in rows]).set_index('Policy')
    st.bar_chart(chart, use_container_width=True, height=315)
    st.caption('A · 24h = original cooldown  ·  B · 72h = longer fixed cooldown  ·  '
               'C · Episode = episode-based initial and follow-up policy.')

    left, right = st.columns(2)
    with left:
        st.metric('B vs A · fewer BP reminders', f"{(orig-rows[1]['bp_pushes'])/orig:.1%}")
    with right:
        st.metric('C vs A · fewer BP reminders', f"{(orig-rows[2]['bp_pushes'])/orig:.1%}")
    st.caption('All three policies notified each of the 61 algorithm-defined '
               'elevated-BP episodes at least once **in this specific simulation**.')

    st.markdown('### Detailed research comparison')
    display_rows = [{
        'Policy': POLICY_NAMES[r['policy']],
        'BP pushes': r['bp_pushes'],
        'Reduction vs A': '—' if i == 0 else f"{(orig-r['bp_pushes'])/orig:.1%}",
        'Repeat pushes within episodes': r['bp_repeat_pushes_within_episode'],
        'Episodes with ≥1 push': f"{r['bp_episodes_with_at_least_one_push']}/{r['bp_episodes']}",
        'All-rule pushes': r['total_pushes_including_fixed_nonbp'],
    } for i, r in enumerate(rows)]
    st.dataframe(pd.DataFrame(display_rows), use_container_width=True, hide_index=True)

    with st.expander('Research details · policy definitions'):
        st.markdown('''**A · Original:** The verified engine's BP-01 output with a 24-hour cooldown.

**B · 72h:** A hypothetical minimum 72-hour interval between BP notifications.

**C · Episode-based:** One initial notification per eligible elevated-BP episode; follow-ups require at least three distinct elevated dates in seven days and at least seven days since the last message. Two successive within-target measured dates reset the episode.

The same 901 BP observations were used for all three strategies. Non-BP outputs and four previously safety-suppressed BP opportunities stayed fixed.''')

    with st.expander('Research details · sensitivity checks'):
        variations = load_sensitivity_results()
        st.dataframe(pd.DataFrame([{
            'Variant': r['variant'], 'BP pushes': int(r['bp_pushes']),
            'Episodes notified': f"{r['bp_episodes_notified']}/{rows[0]['bp_episodes']}"
        } for r in variations]), use_container_width=True, hide_index=True)

    st.warning('Fewer notifications do not demonstrate reduced decision fatigue, better '
               'adherence, clinical appropriateness or maintained patient safety. '
               'Synthetic measurements were not calibrated to real patients, '
               'and no user testing was conducted.', icon='⚠️')


st.title('Digital Diabetes Intervention')
st.caption('EMD 563 Independent Study · Rule-based research prototype · October 2026')
st.info('**Research demonstration only. Not for diagnosis, treatment, or clinical '
        'decision-making.** All patient profiles and readings are synthetic.', icon='🧪')

st.sidebar.header('Explore the study')
page = st.sidebar.radio('Page', ('Patient Demo', 'Simulation Results'))
st.sidebar.divider()
st.sidebar.markdown('**Study at a glance**')
st.sidebar.caption('30 synthetic patients · 2,700 health records · '
                   '32/32 specified rule cases · 841 baseline simulated notifications')
st.sidebar.caption('Audited rule-based engine · fixed patient-facing templates · no LLM in this demo')

if page == 'Patient Demo':
    patient_page()
else:
    results_page()

st.divider()
st.caption('Deterministic simulation, not a clinical validation study. ADA 2026 informs '
           'selected targets; operational decisions also contain explicit research assumptions.')
