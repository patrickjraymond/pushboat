/* The prompts the page gives to copy into Claude Code or another coding agent. */
PB.PROMPTS = {
  list: `Help me prepare my issues for Pushboat. Pushboat gives each issue to a coding agent. The agent sees the issue and the code, and nothing else. It cannot ask me a question while it works.

1. Read my open issues. They are in GitHub Issues or in Linear. If you cannot open them, ask me to paste them.

2. Look at the code, and then put each issue in one of five groups:
   - It is already done. Say how you know.
   - An agent can do it now.
   - It is too big, so it must be split.
   - It is not clear, or it needs a decision from me. Ask me one short question about it, and suggest an answer.
   - A person must do it. For example, it needs a purchase, an account, a real device or a release.

3. Write each issue that an agent can do again, with these four parts:
   Goal: what is true when the work is done, in one or two sentences.
   Done when: what a person can see or run to know that it is done.
   Where: the files, screens or pages, if the issue or the code shows them.
   How to check: the command to run, or the steps to follow.
   Use only what the issue and the code tell you. For a small detail, choose the simplest answer and write your choice in the issue. For anything bigger, ask me.

4. Split each big issue into small ones. One issue is one change that a person can review in a few minutes. Keep it under 600 lines and 25 files.

5. Give each issue a priority. If two issues change the same files, or if one needs the other, say which one is blocked by which.

6. Show me the full list and your questions before you change anything. After I say yes, save the changed issues in Backlog. Ask me which of the issues that are already done you can close. Close only those, and do not delete any issue. Do not move an issue to Ready. I do that myself.`,
  first: `Help me write my first issues for Pushboat. An issue is one small piece of work. Pushboat gives each issue to a coding agent. The agent changes my project, and then Pushboat asks me before the change goes in.

Use plain words. Do not show me file names, commands or code unless I ask.

1. Look at my project first, so that you know what it does.

2. Ask me what I want to improve. Ask one question at a time, and five at most. If my answer is not clear, ask what I want to see instead, and give me two or three examples to choose from. Ask if there is anything else that I want. At the end, ask if there is something that you must not change.

3. Suggest up to five small improvements. Write each one as one sentence that says what will be different for me. Suggest only what I asked for. If you saw another problem, put it in a separate short list and ask me if I want it too.

4. After I say yes, write each improvement as an issue for the agent, with a short title and these four parts. I do not have to read them.
   Goal: what is true when the work is done, in one or two sentences.
   Done when: what a person can see or run to know that it is done.
   Where: the files or screens.
   How to check: the command to run, or the steps to follow.
   If I said that something must not change, write that in each issue.

5. Put the most useful one first. If one must wait for another, write "Blocked by" and its number.

6. Save the issues in GitHub Issues for this project. The tool "gh" on this Mac is already signed in, so use that if you can. If you cannot, give me one block of text that I paste into Terminal and that makes all the issues in the right order. Do not mark an issue as ready. Then tell me to go back to Pushboat, where I choose the first one and press Start.`,
  firstLinear: `Help me write my first issues for Pushboat. An issue is one small piece of work. Pushboat gives each issue to a coding agent. The agent changes my project, and then Pushboat asks me before the change goes in.

Use plain words. Do not show me file names, commands or code unless I ask.

1. Look at my project first, so that you know what it does.

2. Ask me what I want to improve. Ask one question at a time, and five at most. If my answer is not clear, ask what I want to see instead, and give me two or three examples to choose from. Ask if there is anything else that I want. At the end, ask if there is something that you must not change.

3. Suggest up to five small improvements. Write each one as one sentence that says what will be different for me. Suggest only what I asked for. If you saw another problem, put it in a separate short list and ask me if I want it too.

4. After I say yes, write each improvement as an issue for the agent, with a short title and these four parts. I do not have to read them.
   Goal: what is true when the work is done, in one or two sentences.
   Done when: what a person can see or run to know that it is done.
   Where: the files or screens.
   How to check: the command to run, or the steps to follow.
   If I said that something must not change, write that in each issue.

5. Put the most useful one first.

6. Save the issues in Linear, in the team {team}, in Backlog. If one must wait for another, set the relation "Blocked by" in Linear. Words in the text do not make it wait. If you cannot open Linear, give me the text of each issue to paste. Do not mark an issue as ready. Then tell me to go back to Pushboat, where I choose the first one and press Start.`,
  test: `Add one small first test to this project, and one command that runs it.

1. Look at the project and choose the simplest test tool that fits it. Do not add a large framework.
2. Write one test for something that a user of the project would notice if it broke.
3. Run the test and make sure that it passes. Then break the code on purpose, make sure that the test fails, and put the code back.
4. Show me what you changed. After I say yes, commit it and push it to GitHub.
5. Tell me the command that runs the test.`,
};
