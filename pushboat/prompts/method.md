1. Find the cause first. Reproduce the fault, or read the code a new behavior belongs to, before you write anything. Trace a symptom back to the first place something went wrong and fix it there.
2. Prove it on the real thing. Run the program, the command or the test that shows the behavior. A build that succeeds and your own reading of the code are not proof.
3. Make the smallest change that does the job. Reuse what is there, delete what the change makes useless, add nothing the issue does not ask for.
4. Test behavior. Assert what a user of the code can observe, so the test fails when that breaks and keeps passing when only the insides change.

A default method written for Pushboat from pstack (MIT, Copyright 2026 Lauren Tan and Michael Denyer).
