# 2. What was kept of the tests, and what was left behind

The belt is a general form of a program written for one private project, which had 110 tests. Each behavior they checked is listed here in that program's order. 83 are kept as tests of the belt, 6 moved to the tests of the part that now does the work, and 21 are left behind.

Why: a rule that is dropped on purpose should be written down, so nobody has to guess later whether it was lost.

What it costs: the list has to be read beside the tests, since it names behaviors and not test functions.

## Why some were left behind

- It is a rule of one product's own code: 2.
- It rests on one project's own list of projects and tracks: 5, 79, 88, 90, 92.
- A pull request named in a ticket's text is not read: 51, 97.
- There is no second Mac, no clock and no watcher of other jobs, and no separate alarm job: 65, 69, 70, 71, 72, 73, 74.
- App releases and platform tracks belong to one product: 80, 81, 83, 84, 85.
- The owner is asked about a closed pull request instead (number 57), and a ticket that had a run is never offered: 98.

## All 110

1. Every way a run can end has its own row in the table. **Kept**.
2. The planner's instructions send a ticket about the product's text cleanup rules to design. **Left behind**.
3. A stop that one more run can settle gets one: no review verdict, a writer that died, a canceled or late check, a run cut off. Carrying on the same branch and model is the runner's part. **Kept**.
4. A conflicting change that no check will start on is told to merge its base first. **Kept**.
5. A ticket with no project is asked about. **Left behind**.
6. A merge the runner did not see is marked, and nothing starts. **Kept**.
7. A merge only the owner may make is asked about once, and goes on their yes. **Kept**.
8. An investigation that asks the owner leaves the ticket waiting until they answer. **Kept**.
9. A result nobody planned for is investigated once, and its kind recorded once. It files no ticket. **Kept**.
10. An investigation that settles nothing goes to the owner, and a filed fix gets no fix of its own. **Kept**.
11. A filed fix blocks its ticket until it merges. **Kept**.
12. Two hours offline start nothing and cost no ticket a try. Saving a cut-off writer's work is the lanes' part. **Kept**.
13. A question is kept with its recommended answer and cause. **Kept**.
14. Running it again clears the question. **Kept**.
15. The recommended answer reaches the writer, with one more fix round. **Kept**.
16. An answer cut off by an outage is tried again and grants one round. **Kept**.
17. A parked ticket is left alone until it is started again. **Kept**.
18. An answer word nobody knows changes nothing. **Kept**.
19. A ticket is stopped at its time limit even though its writer was replaced. **Kept**.
20. The work of a writer stopped by the time limit is committed and pushed. **Moved** to `tests/test_runner.py`.
21. With a pull request open the limit is an hour longer. **Kept**.
22. A ticket stopped at its limit says why it was stopped. **Kept**.
23. A merge that left a part undone runs again with a new limit. **Kept until 0.2.4, then left behind.** A tracker that follows GitHub closes the issue at the merge, and then nobody built the rest. The writer now gets a second turn before anything merges, and what is still missing is never merged without the owner's yes.
24. A run still finishing after its merge is not stopped. **Kept**.
25. Waiting for a check or a review does not count against the limit. **Kept**.
26. Waiting for a lane does not count. **Kept**.
27. Waiting under a pause does not count. **Kept**.
28. Waiting for a start that keeps being refused does not count. **Kept**.
29. A restart the investigation chose gets one more limit, then the owner decides. **Kept**.
30. An investigation that fails starts no writer, and the owner is asked. **Kept**.
31. A ticket started by hand after the owner's answer has a new limit. **Kept**.
32. A pause, an outage, sleep, a blocker and waiting for the owner do not count. **Kept**.
33. A writer that found nothing to change closes the ticket, and the time limit never outranks that. **Kept**. Since 0.2.4 the writer has to say so in a line of its own. A writer that only made no change is looked into, and its ticket stays open.
34. A cut-off writer's work is committed, and pushed only when its ticket starts again. Nothing is touched while the writer runs. **Moved** to `tests/test_lanes.py`.
35. A dead reviewer's changed folder is cleaned and free after one sweep. **Moved** to `tests/test_lanes.py`.
36. A running reviewer keeps its folder as it is. **Moved** to `tests/test_lanes.py`.
37. Changes in the folder of a ticket that waits for the owner are committed at the next sweep. **Moved** to `tests/test_lanes.py`.
38. An outage moves no clock. **Kept**.
39. A step cut off by an outage is not a try. **Kept**.
40. A refused start is tried 12 times, then investigated, then asked about. **Kept**.
41. A ticket starts in each free lane, and none starts without one. **Kept**.
42. A writer is silent only when no test runs and the Mac was awake. **Kept**.
43. A pause stops every start and is never lifted by the program. **Kept**.
44. The model's usage limit holds starts until it lifts. **Kept**.
45. A pause pressed while offline outlives the outage. **Kept**.
46. A refused sign-in is not an outage, so the sign of life stops. **Kept**.
47. A label a person put on and an open blocker only wait. **Kept**.
48. The highest priority, then the oldest, starts first. **Kept**.
49. A ticket that may not start is left where it is. **Kept**.
50. A ticket with work already open carries on without meeting the readiness rules again. **Kept**.
51. A pull request named in a ticket's text lets it start. **Left behind**.
52. Tickets waiting on someone do not use up the lanes. A ticket now keeps its lane through check and review, and one waiting for the owner holds none. **Kept**.
53. The limit on lanes stops starts. **Kept**.
54. Finished work is not left waiting behind new work. A review never needs a lane of its own, so work already begun now starts first. **Kept**.
55. A pause and the usage limit stop new work. **Kept**.
56. A ticket last run long ago still gets its next step. **Kept**.
57. A pull request closed without merging starts nothing. The owner is now asked once whether to drop the ticket. **Kept**.
58. A refused ticket does not hold back another. **Kept**.
59. Three free lanes and three ready tickets give three starts in one sweep. **Kept**.
60. What starts next and what waits can be listed without changing anything. The page's queue does this now. **Kept**.
61. A silent writer is restarted, investigated and restarted before the owner hears of it. **Kept**.
62. A silent writer that is running a test is left alone. **Kept**.
63. A change open for an hour, or conflicting while it runs, gets its next step. **Kept**. Since 0.2.5 that hour is one with no sign of life: a review that worked well was stopped because its change was old.
64. A healthy run has its own hour, however old its change is. **Kept**, and it goes on after that hour.
65. An alarm about a ticket the program does not look after goes to the owner. **Left behind**.
66. When a lane is free and nothing may start, one line says why. **Kept**.
67. A free lane takes the next ticket that may start. **Kept**.
68. When nothing has merged for three working hours, a stopped ticket is run again, or the record says why none can. **Kept**.
69. A missed scheduled job is run again, investigated once and then left to the owner. **Left behind**.
70. On one Mac a scheduled job is run again locally. **Left behind**.
71. A running watcher does not reload itself. **Left behind**.
72. An investigation of an alarm may run its remedy again or file the fault. **Left behind**.
73. A silent watcher job is reloaded even under a pause. **Left behind**.
74. A pause stops every other alarm remedy. **Left behind**.
75. A pushed version with no check is acted on after ten minutes. **Kept**.
76. It says once how many tickets wait and why. It now says it as a notification, not a comment on a ticket. **Kept**.
77. It says it again when work ran and the lanes went idle once more. It now says it again only when a ticket waits that did not before, or for a new reason: a sweep comes every 30 seconds here, and the old rule would tell the owner the same thing all day. **Kept**.
78. It is silent while something may start, no lane is free or nothing is ready. **Kept**.
79. A ticket with a label but no project is put in that project. **Left behind**.
80. A ready ticket is added to the next phone release. **Left behind**.
81. A ready ticket is added to the next desktop release. **Left behind**.
82. A step that fails leaves the rest of the sweep running. **Kept**.
83. The query for releases is written the way the tracker wants it. **Left behind**.
84. A ticket about the pipeline joins no release. **Left behind**.
85. A ticket that has a release keeps it. **Left behind**.
86. What code cannot be sure of is listed with its reason and not changed. The queue lists it now. **Kept**.
87. Work left in the backlog becomes a ticket that starts at the next sweep. **Kept**.
88. A lined-up ticket about the pipeline needs no platform label. **Left behind**.
89. A ready ticket that may not start is lined up too. **Kept**.
90. Only work the owner opened or a review or tester found is offered. **Left behind**.
91. A ticket not yet sorted is offered. **Kept**.
92. Work on the pipeline waits while work on the product is left. **Left behind**.
93. A new ticket gets the highest priority of those it covers, and none counts as Medium. **Kept**.
94. A ticket that needs design is not offered. It is held by a hold label. **Kept**.
95. Tickets the model says need a decision first are not built. They are now named in the record instead of being labeled. **Kept**.
96. A ticket with an open blocker is not offered. **Kept**.
97. A finding is left out while the pull request its text names is open. **Left behind**.
98. A finished ticket is offered again once its pull request closed unmerged. **Left behind**.
99. When nothing is lined up, the record counts what was left out. **Kept**.
100. A ticket someone already works on is not offered. **Kept**.
101. A new ticket the code may not start is not filed. **Kept**.
102. A ticket is covered once, and a new ticket waits for the one it names. **Kept**.
103. Numbers that name other new tickets still name the same ones when one is dropped. **Kept**.
104. An answer with a field missing files nothing. **Kept**.
105. Nothing is made to wait for a ticket that may never end. **Kept**.
106. Three tickets in line need no plan. **Kept**.
107. When nothing fits, the model is asked again only when the waiting tickets change. **Kept**.
108. A plan that fails is tried again after half an hour. **Kept**.
109. A pause lines nothing up. **Kept**.
110. Installing the background job points it at the installed program. **Moved** to `tests/test_job.py`.
