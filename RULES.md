# Project rules (read at the start of every task)

1. SPEC.md is the single source of truth. Never change its numbers
   (1200 students, 80 teachers, 4 amphitheaters, 12 classrooms, 3 labs of
   30 computers, library 80 seats, cafeteria c=3, printer K=10, timetable,
   arrival rates, Markov matrix P, CO2 model).
2. Do not invent requirements. Students are ONE population (no specialties).
3. Python 3 (simpy, numpy, scipy, matplotlib). Custom LCG (16807, 2^31-1),
   inverse transform, Box-Muller. No numpy.random inside the simulator.
   Fixed seeds everywhere.
4. The 3D view must display REAL simulator output only. No fake animation.
5. Clean commented code, one module per file, type hints, a README.
6. After each phase: run the tests, tell me what you delivered, which SPEC
   items it covers, and wait for my approval.
7. State assumptions explicitly instead of guessing silently.