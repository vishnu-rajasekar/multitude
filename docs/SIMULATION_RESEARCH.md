# Faster daylight, energy and comfort: what to use, and why

*31 October 2026. Written for the question: annual daylight takes upwards of 8 minutes a run; should
Multitude use surrogates, GPU simulation with Cyclops, NVIDIA's newest tools, or something else?*

## The answer

**Use neither first.** For a massing, the expensive part of annual daylight can be worked out once and
reused, so no GPU and no training are needed. This is built and measured:

| | Annual daylight, per room | Needs | Error against strict Radiance |
|---|---|---|---|
| **Multitude's method** (room table, sky mask, year sky, light off the street and neighbours) | 0.016 s | no GPU | 2.6 points on average |
| Radiance, ordinary settings | 0.18 s | 16 CPU threads | 2.3 points on average |
| Radiance, strict settings (the reference) | 0.77 s | 16 CPU threads | – |

Measured on this 2019 Intel MacBook Pro, on 191 rooms cut into real massing on three New York lots,
with real neighbours and the JFK weather file. The rerun recipe is `scripts/daylight_bench.py`; the raw
numbers are in `evals/daylight_bench.json`.

The order I recommend:

1. **Now (done):** precomputed room table, sky mask and year sky. Physics, no training.
2. **Next:** a "check with Radiance" button for the options you shortlist, using real rooms and windows.
   That is the slow, trusted answer, and it also produces training data.
3. **For speed on heavy runs:** Accelerad on an NVIDIA machine, for Radiance runs. Cyclops only as a
   route for people already in Grasshopper. Neither can be our engine (below).
4. **A trained surrogate:** only where physics has no shortcut. That is wind first, and daylight only
   once real floor plans and window choices make the room table too limited.

The handoff already says surrogates need a validated slow evaluator first (section on deferred work).
This work supplies that evaluator, so step 4 now has something to train on.

## Why the shortcut works, and when it stops working

An annual run does three things: trace light through the room for each part of the sky, get the sky's
brightness for each hour, and multiply. Your 8 minutes is almost all the tracing, repeated for each
option. For a massing, the room is an assumption, so the tracing can be done once per facing and
stored. Only "what can this window see?" changes between options, and that takes milliseconds.

It stops working when the room stops being an assumption: real plans, varied windows, balconies, blinds
or glare. The table can grow to a few room types and window shares, but not to arbitrary plans. That
is the point to bring in step 2, and later step 4.

**What the numbers do not show.** Only one room type was tested. The room in the test is the same as the
room in the table, so this is the method at its best. It reads about 2.5 points high on
average. It gives the same 55% verdict as strict Radiance for 93% of rooms overall, but 81% on one lot with many rooms close to that line, so treat a room near 55% as undecided. Lifted masses and plans with holes were not in the test. Blinds are not modelled, so these are not LM-83 or LEED results. Sun is spread over a sky patch
in the fast method and over a much smaller one in the strict run. I have not compared Radiance itself
with measured buildings; I am relying on its published validation.

## Energy and overheating use the same idea

The study uses the ISO 13790 hourly room model, shaded by the same sky masks. All rooms are solved at once.

| Eight test rooms (four facings, mid-building and under a roof) | EnergyPlus | Fast |
|---|---|---|
| Time | 2.3 s a room | 0.52 s for all 8 |
| Heating error, total / worst room | reference | 2% / 9% |
| Cooling error, total / worst room | reference | 5% / 13% |
| Overheating hours error, total / worst room | reference | 9% / 31% |

Total error is the rooms' errors added up without sign, over the reference total. One factor, for glass at low sun angles, was set using these same rooms, so the cooling figure flatters
the method. Rooms were in open sky with no ground contact. Shaded rooms, ground floors and floors open to the air have
not been compared, and they are the next check. Recipe: `scripts/energy_bench.py`.

Albedya, your reference, names EnergyPlus as its engine for room studies. EnergyPlus at about 2 s a room
is fine for one room, and too slow for 180 rooms on every edit. So the shortcut model answers while you
design, and EnergyPlus is the check.

## The options you named

| Option | What it is | Verdict for Multitude |
|---|---|---|
| **Foster + Partners Cyclops** | Free Grasshopper plugin on NVIDIA OptiX: sunlight hours, sky component, radiation, daylight factor, autonomy and illuminance. The firm says "up to 10,000 times faster" for sunlight hours, with no test case given. Its docs mention a CIE 171 benchmark. | **Not an engine for us.** It needs an NVIDIA card (this Mac has AMD and Intel), runs only inside Grasshopper, and the beta expires every 90 days. I found no programmable interface outside Grasshopper and could not read its terms of use. Worth trying through the Rhino panel on a Windows machine, as a cross-check. |
| **Accelerad** (MIT) | GPU Radiance. Its thesis reports annual results 10 times faster than DAYSIM and 25 times faster than the five-phase method. | **Best GPU route to the reference.** Same physics as Radiance. Needs NVIDIA. Its licence is MIT's own, and bundled NVIDIA parts have their own terms, so read them before any commercial use. Last code change on GitHub: Feb 2023. |
| **Foton** (MIT, read 8 Nov 2026) | Annual daylight on the GPU by Radiance's own daylight-coefficient method (light from each of the 145 sky patches to each point, then the year's skies), with its own Perez sky, so Radiance need not be installed. Metal on Apple silicon, Vulkan on Windows and Linux ray-tracing GPUs, and a slower CPU version with the same answers. Checked against converged Radiance on 106 models: daylight autonomy within 0.2 points on a typical room. Its page gives 6.1 s for 9,216 points on an M4 Pro. Takes plain geometry arrays as well as Honeybee models. Version 0.3, very new, written largely by an LLM against Radiance as its target. Daylight only: no energy or heat. | **Best candidate for "check precisely".** It would trace the real massing, neighbours and every room, instead of the stored room and a sky mask; at its quoted speed our 72,000 points would take about 45 s on Apple silicon. Not on this Mac: Metal needs Apple silicon, and this one has an Intel CPU with an AMD card, so it runs the CPU version. Measured here (8 Nov, version 0.3.6, in a scratch environment outside the project): the worst E12 lot's 2,400 points, the same scene and sky, at `preview` quality took 353 s, against 52 s for strict Radiance and 7 s for ordinary Radiance; it read 3.5 points from strict Radiance (bias -0.8, same 55% verdict for 85% of rooms), about what our quick method reads in 0.6 s. So on this machine it is neither faster nor closer. Use its plain-array interface, not Honeybee (AGPL/GPL). Also a faster reference for E12 on a machine it runs well on. |
| **ClimateStudio** | Paid Rhino plugin. Radiance-based path tracing and EnergyPlus; claims "1000x the speed" with no benchmark shown. | **The reference for what the modules should answer**, not something we can reuse. |
| **Albedya** | French web tool. Site study, urban study with a heliodon, and a room study on EnergyPlus: overheating hours, energy, glazing sun. No mention of GPU or AI. | **Closest in spirit.** It suggests a useful, plain set of outputs. Prices were not on the pages I could read. |
| **Autodesk Forma** | Autodesk says rapid wind and noise use machine learning. Daylight potential works from how much of the sky a facade area sees. | **Evidence for this approach:** its daylight potential is also sky exposure. I read search excerpts only; the page refused automated reading. |
| **NVIDIA PhysicsNeMo** | Apache-2.0 framework for training physics surrogates. The Omniverse blueprint's example is car aerodynamics. | **The right tool for a wind surrogate later.** Training needs an NVIDIA GPU, which means owning one or paying for cloud time. That conflicts with "never spend money" unless a free route appears. |
| **Autodesk XLB** | Apache-2.0 lattice Boltzmann fluid solver, built for GPUs. | **Candidate for making wind training data.** Not tried. |
| **PhysicsX, Neural Concept, Emmi AI, Arena Physica, Pasteur Labs, BeyondMath** | AI simulation firms in CDFAM's lists (2024 to 2026). | **Watch, do not depend on.** Their published focus is engineering products, and I found no building daylight work. Emmi's framework is free for research and piloting, with a licence needed for commercial use. I read lists of companies, not their talks. |
| **Infrared.city** | Commercial AI wind and sun, trained on CFD. Claims 90% accuracy. | **Reference for what a wind surrogate looks like.** The claim is the vendor's own. |
| **Published daylight surrogates** | Neural nets and GANs trained on Radiance, for offices and single rooms. One search summary mentioned a 600-fold speedup. | **Not yet.** I could read only abstracts and summaries (the journals refused automated reading), so I give no accuracy figures. They trade the physics for a training set, for a problem where physics already has a shortcut at massing stage. |

**Licences that shaped this:** Radiance and EnergyPlus are free with BSD-style licences, and only used to
make stored data and to check results. pythermalcomfort is MIT. Ladybug Tools is AGPL-3.0, so I did not
use it: building on it would put this whole app under the AGPL. Our diagrams and models are our own code.

## Next steps, in order

1. **Compare shaded and ground-floor rooms with EnergyPlus**, and more room shapes with Radiance.
2. **More room types:** depth and window share, because window share is the first thing a designer will
   want to change. About 25 s of Radiance per room type on this machine, then stored.
3. **"Check with Radiance" on shortlisted options**, with the runtime and the difference from the fast
   answer shown side by side. Foton (above) could be the engine for it on a machine with a supported
   GPU.
4. **Instant feedback while dragging:** run the sky mask in the browser. three-gpu-pathtracer (MIT) and
   WebGPU work on any graphics card, including this Mac's, unlike OptiX.
5. **Wind.** There is no physics shortcut here, so it is where a trained model pays. It needs a CFD
   source, a GPU, and a decision about cost.

## Sources

- Cyclops: [Rhino blog](https://blog.rhino3d.com/2025/04/foster-partners-launches-cyclops-plugin.html), [docs](https://docs.cyclops.fosterandpartners.com/), [CIBSE Journal](https://www.cibsejournal.com/?p=34029), [NVIDIA case study](https://www.nvidia.com/en-us/case-studies/foster-partners/), [RIBA](https://www.riba.org/work/insights-and-resources/professional-features/ai-professional-features/how-does-a-new-free-digital-tool-help-architects-design-more-sustainable-buildings/)
- Foton: [repository and README](https://github.com/snjsomnath/foton), [Python API](https://github.com/snjsomnath/foton/blob/main/docs/python-api.md), [installation and platforms](https://github.com/snjsomnath/foton/blob/main/docs/installation.md)
- Accelerad: [project page](https://nljones.github.io/Accelerad), [thesis](https://nljones.github.io/mit_thesis.html), [MIT licence](https://web.mit.edu/SustainableDesignLab/projects/Accelerad/accelerad_eula.html)
- ClimateStudio: [Solemma](https://www.solemma.com/climatestudio). Albedya: [site](https://www.albedya.fr). Forma: [Autodesk](https://www.autodesk.com/products/forma/environmental-impact-analysis). Infrared.city: [profile](https://datadrivenaec.com/tools/infrared-city)
- NVIDIA: [PhysicsNeMo](https://github.com/NVIDIA/physicsnemo), [blueprint](https://developer.nvidia.com/blog/rapidly-create-real-time-physics-digital-twins-with-nvidia-omniverse-blueprints). [Autodesk XLB](https://github.com/Autodesk/XLB). [three-gpu-pathtracer](https://github.com/gkjohnson/three-gpu-pathtracer)
- CDFAM: [archive](https://cdfam.com/archive/), [Barcelona 2026](https://cdfam.com/barcelona-2026/). Emmi AI: [Noether licence](https://www.emmi.ai/news/noether-framework-industry-grade-deep-learning-for-engineering-ai-now-open-source)
- Engines: [Radiance](https://github.com/LBNL-ETA/Radiance), [EnergyPlus](https://github.com/NatLabRockies/EnergyPlus), [pythermalcomfort](https://pypi.org/project/pythermalcomfort/)
- Installing the reference engines (needed for the two bench scripts, not for the app): unpack Radiance's macOS zip to `.tools/rad/` and EnergyPlus's tar.gz to `.tools/ep/`.
