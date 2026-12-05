# Enrollment Requirement Validator
**Project 23 · Aldrich Miguel**

## Student and reviewer workflow

1. **Student signs in.** The screen lists the requirements and the deadline for that student's case.
2. **Student submits references.** Flutter checks formatting. The API independently checks the data and compares the submission with the SQLite checklist.
3. **Missing items appear in the deficiency notice.** The API saves the case as **Needs correction** and schedules a reminder and a deadline escalation. The student can see notices in **Activity**.
4. **Student saves corrections.** When all required references are present, the API moves the case to **Ready for review** and cancels pending deficiency jobs.
5. **Reviewer opens the case.** The reviewer checks the references and chooses **Verify checklist** or **Return for correction** with a note. A return lets the student update and resubmit the checklist.
6. **Student sees Complete.** Verification becomes visible in the student's view and the checklist becomes read-only. The activity history records the decision.

```mermaid
flowchart TD
  A["Submit checklist"] --> B{"Missing items?"}
  B -->|Yes| C["Show deficiency notice"]
  C --> D["Schedule follow-up"]
  D --> A
  B -->|No| E["Review checklist"]
  E -->|Return| A
  E -->|Verify| F["Mark complete"]
```

## Automation and manual follow-up

The server starts an internal polling worker. A due job records its result and attempt count. A temporary failure schedules another try after three seconds, up to three attempts for a persistent temporary failure. A permanent failure goes directly to **Manual review**. A reviewer can record manual follow-up from **Activity & automation**. A database job key prevents duplicate reminder or escalation jobs for the same case and type.

## Responsibility by component

| Component | Responsibility |
|---|---|
| Flutter Web | Renders responsive checklist and review flows, checks form formatting, and displays feedback from the API. |
| Python API | Authenticates sessions, checks ownership and reviewer permissions, validates references, and commits controlled status changes. |
| SQLite | Stores users, hashed sessions, checklist references, jobs, and activity. |
| Automation worker | Processes due reminders and escalations and records recovery or manual-review outcomes. |

## Demonstration sequence

Use fictional reference codes **DEMO-APP-001**, **DEMO-REC-001**, and **DEMO-CLR-001**. Submit just the first reference and show the deficiency notice. Save the second and third references and show **Ready for review**. Sign in as the reviewer and verify the checklist. Sign in again as the student and show **Complete**. If the live demo is interrupted, use the Week 18 screenshots and the indexed API results to explain the same sequence.
