\## 1. Technical \& Architectural Requirements

\* \*\*Languages \& Libraries:\*\* Python 3 (`simpy`, `numpy`, `scipy`, `matplotlib`); optional secondary tool: JMT or a Petri net tool.

\* \*\*System Scope \& Classification:\*\*

&#x20; \* Operating hours: 07:30 to 18:00 (single working day).

&#x20; \* Timetable: Six 1h30 sessions (`08:00–09:30`, `09:40–11:10`, `11:20–12:50`, `13:00–14:30`, `14:40–16:10`, `16:20–17:50`).

&#x20; \* Entities: Students and teachers.

&#x20; \* System classification required (static/dynamic, deterministic/stochastic, discrete/continuous) with explicit simplifying assumptions.

\* \*\*Finite State Machines (FSM):\*\*

&#x20; \* Teaching room states (e.g., \*Free, Reserved, Occupied, Cleaning, Out of service\*) and triggering events.

&#x20; \* Lab computer states and triggering events.

\* \*\*Random Number \& Variate Generation (Custom Implementation):\*\*

&#x20; \* Linear Congruential Generator (LCG): $X\_{i+1} = 16807\\,X\_i \\pmod{2^{31}-1}$; verify period on a small modulus; validate via $\\chi^2$, Kolmogorov-Smirnov ($\\alpha = 0.05$), and runs-up-and-down tests against Python's built-in generator.

&#x20; \* Inverse transform sampling for exponential and discrete variates; Box-Muller transform for normal variates.

\* \*\*Discrete-Event Simulator (SimPy — Process-Interaction View):\*\*

&#x20; \* Arrival source process driven by time-varying rate $\\lambda(t)$.

&#x20; \* Student process following the timetable, transitioning between locations via the Markov chain, and seizing SimPy resources (cafeteria, printer, labs).

&#x20; \* Statistical counters tracking occupancy over time, waiting times, rejections, and resource utilizations.

\* \*\*Verification \& Validation:\*\*

&#x20; \* Small-scale trace verification against hand simulation (e.g., 5 students, 1 room) and flow conservation check ($\\text{arrivals} = \\text{departures} + \\text{people present}$).

&#x20; \* Simulation type classification: terminating simulation for full-day metrics; steady-state analysis for noon cafeteria peak using \*\*Welch's method\*\* to determine warm-up period.

&#x20; \* Replications: $\\ge 20$ independent replications; compute required sample size $n$ for target precision.

&#x20; \* Validation against Week 3 analytical values (constant rates/exponential laws) and Week 1 empirical campus measurements.

&#x20; \* Sensitivity analysis on cafeteria waiting time and lab saturation.

&#x20; \* Reproducibility: Fixed random seeds across all scripts/notebooks.



\---



\## 2. Input Parameters \& Default Values



| Element / Subsystem | Parameter \& Default Value |

| :--- | :--- |

| \*\*Population\*\* | $1200$ enrolled students; $80$ teachers |

| \*\*Rooms \& Capacities\*\* | $4$ amphitheaters ($200$ seats each); $12$ classrooms ($40$ seats each); $3$ computer labs ($30$ computers each); $1$ library ($80$ seats) |

| \*\*Entrance Arrival Rate $\\lambda(t)$\*\* | `07:30–08:00`: $15\\text{ students/min}$<br>`08:00–09:30`: $3\\text{ students/min}$<br>`09:30–11:20`: $4\\text{ students/min}$<br>`11:20–13:00`: $3\\text{ students/min}$<br>`13:00–14:40`: $5\\text{ students/min}$<br>`14:40–18:00`: $1\\text{ student/min}$ |

| \*\*Faculty Sojourn Time\*\* | $\\mathcal{N}(\\mu = 5\\text{ h}, \\sigma = 1.5\\text{ h})$, truncated at minimum $1\\text{ h}$ |

| \*\*Cafeteria\*\* | $c = 3$ counters; arrivals: $2\\text{ students/min}$ (`11:30–13:30`), $0.3\\text{ students/min}$ (otherwise); service time: $\\text{Exp}(\\text{mean} = 1.2\\text{ min})$ ($\\mu = 1/1.2\\text{ min}^{-1}$) |

| \*\*Printing Service\*\* | $c = 1$ printer; arrivals: $0.4\\text{ jobs/min}$; service time: $\\text{Exp}(\\text{mean} = 2\\text{ min})$ ($\\mu = 0.5\\text{ min}^{-1}$); system capacity $K = 10$ jobs (waiting + in service) |

| \*\*Free-Access Labs\*\* | Arrivals: $0.5\\text{ students/min}$; session length: $\\text{Exp}(\\text{mean} = 45\\text{ min})$; $1$ computer per student ($c \\in \\{30, 60, 90\\}$) |

| \*\*Classroom Air Quality\*\* | Volume $V = 200\\text{ m}^3$; $\\text{CO}\_2$ generation $G = 0.018\\text{ m}^3/\\text{h}$ per student; outdoor $C\_{\\text{out}} = 420\\text{ ppm}$; ventilation $Q \\in \[100, 1500]\\text{ m}^3/\\text{h}$ (closed to open windows); comfort threshold $\\le 1000\\text{ ppm}$; occupancy $n = 40$ students over $1\\text{h}30$ |



\---



\## 3. Mathematical Formulas \& Analytical Models



\### Stochastic Processes \& Goodness-of-Fit

\* \*\*Goodness-of-Fit:\*\* Sample mean, variance, histogram, parameter estimation, $\\chi^2$ test, and Kolmogorov-Smirnov test at significance level $\\alpha = 0.05$.

\* \*\*Non-Homogeneous Poisson Process:\*\* Piecewise-constant arrival rate $\\lambda(t)$; compute expected arrivals $\\mathbb{E}\[N(7{:}30, 9{:}30)] = \\int\_{7{:}30}^{9{:}30} \\lambda(t)\\,dt$.



\### Discrete-Time Markov Chain (30-Minute Location Transitions)

\* \*\*State Space:\*\* $S = \\{C\\text{ (Classroom)}, L\\text{ (Lab)}, B\\text{ (Library)}, F\\text{ (Cafeteria)}, O\\text{ (Outdoor)}\\}$.

\* \*\*Default Transition Matrix $P$:\*\*

$$P = \\begin{pmatrix}

0.60 \& 0.10 \& 0.10 \& 0.10 \& 0.10 \\\\

0.20 \& 0.50 \& 0.10 \& 0.10 \& 0.10 \\\\

0.30 \& 0.10 \& 0.40 \& 0.10 \& 0.10 \\\\

0.40 \& 0.10 \& 0.10 \& 0.30 \& 0.10 \\\\

0.40 \& 0.10 \& 0.15 \& 0.15 \& 0.20

\\end{pmatrix}$$

\* \*\*Transient \& Stationary Analysis:\*\*

&#x20; \* Initial distribution: $\\pi(0) = (0, 0, 0, 0, 1)$.

&#x20; \* Transient state probabilities for $t = 1, \\dots, 8$: $\\pi(t) = \\pi(0)P^t$.

&#x20; \* Verify irreducibility and aperiodicity; solve stationary distribution $\\pi = \\pi P$ with $\\sum\_i \\pi\_i = 1$; compute expected library headcount for $N = 900$ students ($900 \\cdot \\pi\_B$).



\### Queueing Theory \& Operational Laws

\* \*\*Cafeteria ($M/M/c$):\*\* Compute server utilization $\\rho = \\frac{\\lambda}{c\\mu}$, idle probability $\\pi\_0$, probability of waiting $P\_W$ (Erlang C), mean queue length $L\_q$, mean queue wait $W\_q$, and mean sojourn time $W$. Solve for minimum $c$ such that $W\_q < 2\\text{ min}$.

\* \*\*Printing Service ($M/M/1/K$):\*\* Compute stationary state probabilities $\\pi\_k$ ($k=0,\\dots,K$), blocking/rejection probability $P\_{\\text{reject}} = \\pi\_K$, effective throughput $\\lambda\_{\\text{eff}} = \\lambda(1 - \\pi\_K)$, and mean system time $W$. Solve for minimum $K$ such that $\\pi\_K < 0.01$.

\* \*\*Free-Access Labs ($M/M/c/c$):\*\* Compute blocking probability via the \*\*Erlang B formula\*\* for $c \\in \\{30, 60, 90\\}$ computers.

\* \*\*Operational Laws:\*\* Apply the Utilization Law ($U = X \\cdot S$) and Little's Law ($L = \\lambda W$) to empirical data and compare with analytical queue results.



\### Petri Nets \& Stochastic Petri Nets (SPN)

\* \*\*Lab Allocation Petri Net:\*\* Synchronize lab availability and technician availability for scheduled sessions; enforce mutual exclusion for free-access students when a session is active.

\* \*\*Structural \& Behavioral Analysis:\*\* Define $\\text{Pre}$, $\\text{Post}$, and incidence matrix $C = \\text{Post} - \\text{Pre}$; construct reachability graph for a small initial marking $M\_0$; compute P-invariants ($y^T C = 0$); verify boundedness, liveness, and absence of deadlock.

\* \*\*SPN / CTMC:\*\* Assign exponential firing rates to transitions, derive the isomorphic Continuous-Time Markov Chain (CTMC), and compute the long-run fraction of time the lab is used for scheduled sessions.



\### Continuous Air Quality ODE Sub-Model

\* \*\*Governing Differential Equation:\*\*

$$\\frac{dC}{dt} = \\frac{n\\,G \\cdot 10^6}{V} - \\frac{Q}{V}(C - C\_{\\text{out}})$$

\* \*\*Numerical Integration \& Optimization:\*\* Solve over $t \\in \[0, 1.5\\text{ h}]$ for $n = 40$ across multiple values of $Q$ using both \*\*Forward Euler\*\* and \*\*4th-Order Runge-Kutta (RK4)\*\*; compare against the analytical exact solution; find minimum $Q$ such that $C(t) \\le 1000\\text{ ppm}$ for all $t \\in \[0, 1.5\\text{ h}]$.



\---



\## 4. Expected Outputs \& Experimental Scenarios

\* \*\*Statistical \& Analytical Outputs:\*\*

&#x20; \* Empirical measurement dataset (spreadsheet: entrance counts in 5-min bins over 30 min, 20 cafeteria service times, library free seats every 15 min).

&#x20; \* Fitted distributions with $\\chi^2$ and K-S test statistics, $\\lambda(t)$ plot, Markov transition graph, $\\pi(1\\dots 8)$, and stationary vector $\\pi$.

&#x20; \* Analytical metrics ($\\rho, \\pi\_0, P\_W, L\_q, W\_q, W, \\pi\_K, \\lambda\_{\\text{eff}}$, Erlang B values, minimum $c$ and $K$), Petri net matrices/reachability graph/P-invariants, and SPN steady-state session fraction.

&#x20; \* Euler vs. RK4 vs. exact $\\text{CO}\_2$ trajectories and critical ventilation threshold $Q\_{\\min}$.

\* \*\*Simulation Experiment Outputs:\*\*

&#x20; \* $95\\%$ confidence intervals across $\\ge 20$ replications for hourly occupancy, room occupation rates, waiting times, queue lengths, and rejection rates.

&#x20; \* \*\*Required What-If Scenarios (minimum 3 compared to baseline):\*\*

&#x20;   1. $+20\\%$ student population.

&#x20;   2. One computer lab closed for maintenance.

&#x20;   3. Cafeteria opens $+1$ counter at noon OR lunch break shifted.

&#x20;   4. Timetable shifted by $+30\\text{ min}$ for half of the student groups.

&#x20;   5. One custom group-proposed scenario.

&#x20; \* Cross-tool comparison metrics (Python simulator vs. JMT or Petri net tool).



\---



\## 5. Visualization \& Interactive 3D Rules

\* \*\*Dashboard Requirements:\*\*

&#x20; \* Build a dashboard (e.g., an interactive web page or Matplotlib figures) displaying:

&#x20;   1. Room occupation rates over the working day by room type.

&#x20;   2. Queue lengths over time at the cafeteria and printing service.

&#x20;   3. $95\\%$ confidence intervals compared across experimental scenarios.

\* \*\*Interactive 3D Visualization \& Animation Rules (Custom Requirement):\*\*

&#x20; \* \*\*3D Faculty Campus Layout:\*\* Render a 3D spatial model of the faculty buildings/zones (4 amphitheaters, 12 classrooms, 3 computer labs, 1 library, cafeteria with 3 counters, printing service, and outdoor spaces) using a web-based 3D engine (e.g., Three.js / WebGL or Plotly 3D).

&#x20; \* \*\*Real-Time Dynamic State Mapping:\*\*

&#x20;   \* Animate room occupancy levels over the working day (`07:30–18:00`) via dynamic color gradients, fill heights, or animated agent particles moving between locations according to the simulation trace.

&#x20;   \* Visualize live queue lengths at the cafeteria and printing service as 3D waiting lines or dynamic bar/stack indicators.

&#x20;   \* Display classroom $\\text{CO}\_2$ concentration levels ($C(t)$) visually (e.g., color-coded air-quality overlays shifting toward red as levels approach $1000\\text{ ppm}$).

&#x20; \* \*\*User Interaction Controls:\*\*

&#x20;   \* \*\*Camera Controls:\*\* Free 3D orbit, pan, zoom, and preset camera viewpoints (e.g., overview, cafeteria, labs, classrooms).

&#x20;   \* \*\*Time Scrubber \& Playback:\*\* Play, pause, simulation speed multiplier, and timeline slider spanning `07:30` to `18:00`.

&#x20;   \* \*\*Inspection \& Scenario Switching:\*\* Click/hover tooltips on rooms and queues showing exact headcount, utilization, wait time, and $\\text{CO}\_2$ ppm, plus a dropdown to switch between baseline and what-if scenarios.

