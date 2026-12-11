# Evaluation report

Answer accuracy: 23/44 (52.3%).
Answerable questions: 16/35.
Refusals: 7/9.
Retrieval accuracy at 5: 35/35 (100.0%).

| ID | Team | Expect | Correct | Retrieval |
| --- | --- | --- | --- | --- |
| 1 | hr | answer | True | True |
| 2 | hr | answer | True | True |
| 3 | hr | answer | True | True |
| 4 | hr | answer | True | True |
| 5 | hr | answer | True | True |
| 6 | finance | answer | True | True |
| 7 | finance | answer | True | True |
| 8 | finance | answer | True | True |
| 9 | finance | answer | True | True |
| 10 | finance | answer | True | True |
| 11 | general | answer | True | True |
| 12 | general | answer | True | True |
| 13 | general | answer | True | True |
| 14 | general | answer | False | True |
| 15 | general | answer | False | True |
| 16 | general | answer | False | True |
| 17 | general | answer | False | True |
| 18 | general | answer | False | True |
| 19 | general | answer | True | True |
| 20 | general | answer | False | True |
| 21 | general | answer | True | True |
| 22 | general | answer | False | True |
| 23 | general | answer | False | True |
| 24 | general | answer | False | True |
| 25 | general | answer | True | True |
| 26 | general | answer | False | True |
| 27 | general | answer | False | True |
| 28 | general | answer | False | True |
| 29 | general | answer | False | True |
| 30 | general | answer | False | True |
| 31 | general | answer | False | True |
| 32 | general | answer | False | True |
| 33 | general | answer | False | True |
| 34 | general | answer | False | True |
| 35 | general | answer | False | True |
| 36 | general | refuse | True |  |
| 37 | general | refuse | True |  |
| 38 | general | refuse | True |  |
| 39 | general | refuse | True |  |
| 40 | finance | refuse | True |  |
| 41 | general | refuse | False |  |
| 42 | general | refuse | False |  |
| 43 | hr | refuse | True |  |
| 44 | general | refuse | True |  |

## Chunking

Employee Handbook only, questions 15–35. Search uses the same embedding, keyword overlap, and rerank as the API, and keeps the top 5 even when the rerank score is below the API cutoff of 1.0. No model was called. The on-disk API index stayed in subsection mode.

Subsection chunks: 196. Chapter chunks: 27.

Hit rate at 5 counts a question when every expected subsection sits inside those top 5. Questions 26 and 33 cite two subsections, so both must be present. In chapter mode the match is the ## chunk whose text still contains that ### heading. A top hit counts when the first heading is one of those subsection headings.

| Mode | Hit rate at 5 | Expected subsection is the top hit |
| --- | --- | --- |
| subsection | 21/21 | 17/21 |
| chapter | 19/21 | 0/21 |

| ID | Expected | Subsection hit@5 | Subsection top heading | Chapter hit@5 | Chapter top heading |
| --- | --- | --- | --- | --- | --- |
| 15 | 5.3 | True | 5.3 Working from Another Location | True | 26. Frequently Asked Questions |
| 16 | 5.4 | True | 5.4 Home Office Support | True | 26. Frequently Asked Questions |
| 17 | 6.6 | True | 6.6 Performance Improvement Plans | True | 6. Performance Management |
| 18 | 7.4 | True | 7.4 Tuition Support for Degrees | True | 7. Learning and Development |
| 19 | 8.3 | True | 8.3 Retirement Savings | True | 26. Frequently Asked Questions |
| 20 | 8.5 | True | 8.5 Employee Assistance Programme | True | 8. Benefits and Wellbeing |
| 21 | 9.2 | True | 9.2 Laptop Refresh | True | 9. Equipment and Workspace |
| 22 | 10.3 | True | 22.2 Pune Office | True | 22. Office Guides |
| 23 | 11.5 | True | 11.5 Data Classification | True | 11. Information Security and Data Privacy |
| 24 | 19.4 | True | 19.4 On-Call Allowance | True | 19. On-Call and Out-of-Hours Support |
| 25 | 20.3 | True | 20.3 The Referral Programme | True | 20. Recruitment, Referrals and Internal Mobility |
| 26 | 21.2, 21.3 | True | 21.2 Relocation Package | True | 21. Relocation and Business Travel |
| 27 | 22.3 | True | 8.6 Cafeteria and Refreshments | True | 8. Benefits and Wellbeing |
| 28 | 23.5 | True | 23.5 Volunteering | True | 23. Culture, Events and Community |
| 29 | 24.2 | True | 24.2 Manager Essentials Training | True | 24. A Guide for People Managers |
| 30 | 18.8 | True | 18.8 Redundancy and Restructuring | True | 18. Leaving the Company |
| 31 | 19.8 | True | 19.8 After the Incident | False | 18. Leaving the Company |
| 32 | 3.6 | True | 3.6 Notice Periods | True | 18. Leaving the Company |
| 33 | 11.3, 10.6 | True | 26.3 Security and Safety | False | 26. Frequently Asked Questions |
| 34 | 3.5 | True | 3.5 Probation | True | 3. Employment Basics |
| 35 | 19.3 | True | 13.6 Escalating Service Incidents | True | 13. Working with Customers |

### What the run showed

Splitting the handbook into 196 subsections kept the cited heading at rank 1 for 17 of 21 questions, and kept every cited subsection inside the top 5 for 21 of 21. Collapsing it into 27 chapters put the chapter that contains the cited subsection in the top 5 for 19 of 21. The top heading was the subsection itself for 0 of 21, because a chapter result is titled with the ## heading. The API drops a rerank score below 1.0. Under that cutoff, subsection hit rate at 5 was 21/21 and chapter hit rate at 5 was 5/21. A long chapter often scores below 0 even when it is the closest chapter. Subsection mode did not rank the expected subsection first on questions 22, 27, 33, 35. Chapter mode missed hit@5 on questions 31, 33.

### Questions 31 and 35

Question 31 asks for the post-incident review deadline: 5 working days, in subsection 19.8. Question 35 asks when an unacknowledged Severity 1 incident escalates: 10 minutes, in subsection 19.3. Those two rules sit next to each other in chapter 19, On-Call and Out-of-Hours Support. Subsection 19.3 also says Severity 1 is acknowledged within 5 minutes. Subsection 13.6 says a Severity 1 customer incident is acknowledged within 5 minutes and does not mention the 10-minute escalation. Other sections use "5 working days" for different deadlines, including formal grievances in 17.4 and hiring outcomes in 20.1. Chapter mode stores 19.3 and 19.8 in one chunk, so a hit on chapter 19 returns 5 minutes, 10 minutes, and 5 working days together.

Question 31 expected 19.8.

- Subsection top 5: 19.8 After the Incident; 17.4 Formal Grievances; 10.6 Reporting Accidents and Near Misses; 9.3 Looking After Equipment; 24.5 Approvals and Response Times
- Chapter top 5: 18. Leaving the Company; 13. Working with Customers; 12. Communication and Collaboration; 17. Raising Concerns and Resolving Disagreements; 20. Recruitment, Referrals and Internal Mobility

Subsection search ranks 19.8 first, so the 5-working-day review is separate from the 5-minute and 10-minute rules. Chapter search does not place chapter 19 in the top 5. Chapter 18 leads, and the rest mix other working-day deadlines with chapter 13, whose customer-incident rule is the 5-minute acknowledgement. The 5-working-day review is missed.

Question 35 expected 19.3.

- Subsection top 5: 13.6 Escalating Service Incidents; 19.3 Response Commitments; 19.8 After the Incident; 19.7 Incident Commander Duties; 11.10 Reporting a Security Incident
- Chapter top 5: 13. Working with Customers; 19. On-Call and Out-of-Hours Support; 17. Raising Concerns and Resolving Disagreements; 25. Glossary; 3. Employment Basics

Subsection search ranks 13.6 first. That section has the 5-minute acknowledgement and not the 10-minute escalation. 19.3 is still inside the top 5. Chapter search ranks chapter 13 first and chapter 19 behind it. The first chunk does not contain the 10-minute escalation.
