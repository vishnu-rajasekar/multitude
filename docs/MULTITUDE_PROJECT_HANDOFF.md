# Multitude: project handoff for Codex and Claude

**Prepared for Vishnu Kumar | 28 October 2026 | Planning baseline v1**

This document preserves the important context from a retiring project-planning conversation. It is intended to let Codex and Claude establish a repository, work together, and develop the project without requiring the original chat.

**Read this first:** Multitude is a modular, interactive feasibility and design system. Its long-term scope connects urban planning, urban design, architecture, environmental design, façades, structures and building services. Development must proceed through small working releases. The immediate task is to establish the shared project model and demonstrate a bounded site-to-concept workflow.

This handoff describes requirements, prior recommendations and proposed implementation defaults. It does not report a completed application. No Multitude application, repository, deployment, validated planning adapter or selected NYC parcel has been established in the supplied project conversation. Inspect the destination workspace for newer work before assuming it is empty.

## 1. Product purpose and why Vishnu is building it

The project began as a portfolio pilot for a Computational Design Engineer application at Build. A second reference was OXMAN's EDEN Systems Architect role, which prompted discussion of geospatial data, reproducibility, simulation validity and multidisciplinary reasoning. The earlier reading of Build emphasised site layouts, maps, spatial tools, CAD outputs and interfaces clients can operate; EDEN was a broader systems-architecture reference, not an identical role.

Vishnu explicitly challenged the value of building another generic site explorer with AI. A map, generated blocks and attractive environmental overlays alone would provide limited differentiation. The portfolio should show architectural authorship, computational design methods, meaningful engineering judgement, credible evaluation and usable software.

The working product statement is:

> Multitude helps a designer move from a city and a development brief to a site, architectural alternatives and connected environmental and engineering strategies, while making the rules, assumptions, consequences and unresolved questions visible.

Multitude should help answer:

- Where could this programme belong, and what do we know about candidate sites?
- What spatial arrangements can this site accommodate under the implemented constraints?
- How can a designer explore different arrangements, retain valuable decisions and develop an option?
- How do context, climate, resources and engineering assumptions change the design?
- Which early façade, structural and services strategies are plausible, and why?
- When an input changes, which conclusions remain valid and which require another study?

The tool should work through its normal interface before an agent is added. A later agent should operate the same explicit commands and study APIs.

## 2. Decision register: requirements, defaults and open choices

These distinctions prevent earlier assistant suggestions from becoming accidental requirements.

| Topic | Status | Handoff position |
|---|---|---|
| Product scope | Explicit user direction | A holistic, modular feasibility generator connecting site selection, architecture, environmental design, façade, structure and MEP/HVAC. |
| Development approach | Explicit user direction | Develop in stages, with RIBA and existing products such as Forma informing the workflow. |
| Data language | Explicit user direction | Use a city with English-language datasets. São Paulo was superseded for this reason. |
| First city | Latest assistant recommendation | New York City is the working default because of its public lot, zoning and building data. It was recommended in the final planning response, rather than separately confirmed by the user. Proceed with a bounded NYC data check unless newer instructions change it. |
| First use/programme | Proposed default | Residential is a useful bounded pilot. It is not a requirement to use exactly 25 homes or a particular competition brief. |
| Design methods | Explicit user preference | Prioritise grammar-based design, aggregation and interactive automated exploration over ML. WFC and agent-based methods are candidates when useful. |
| Climate strategies | Explicit user direction | Use climate classification and site conditions to suggest passive architectural and envelope strategies. |
| Rules of thumb | Explicit user direction | Support early feasibility and strategic decisions with explainable rules and declared limits. |
| Agent | Explicit user direction | Multitude is the tool first; its agent can come later. |
| Renewables and systems | Explicit user direction | Solar/PV, solar thermal, heating and related systems belong on a later roadmap. Early sun and shadow studies remain relevant. |
| Frontend and backend | Explicit user direction | Both should perform substantive work. |
| UI | Explicit user direction | Extremely simple visual language, white background, constant-width typography, clean layout and restrained diagrams inspired by ClimateStudio. |
| Stack | Earlier assistant proposal | React/TypeScript, MapLibre, Python/FastAPI, Shapely, pyproj, SQLite and versioned results. Versions, rendering details and deployment are not selected. |
| Repository/reuse | Earlier recommendation | Start a small dedicated application, selectively reusing suitable methods from personal work. No existing repository has been selected for Multitude. |
| Pilot boundary | Latest assistant recommendation | Releases 1–3, covering selected RIBA Stage 1–2 decisions, with structural/HVAC assumptions initially simple and explicit. |
| Name | Explicit user direction (28 Oct 2026) | The project is called **Multitude**. It was previously shorthand "SE"; earlier names included Site Explorer and Site Studies. Task IDs use the prefix MT-. |
| Budget/deadline | Unresolved | No firm hours cap, application deadline or weekly availability was supplied. Prior estimates are planning assumptions, not commitments. |

Do not stop routine setup to reconfirm all of these. Document reversible assumptions and proceed. Ask a focused question when a choice would materially change the first experiment, require unavailable information or commit substantial additional effort.

## 3. Relevant background and potential reuse

Vishnu works across architecture, computational design, façades and engineering. Current context identifies EOC's London façades/digital-design work, preceded by work at Bollinger + Grohmann. Relevant recent themes include geometry rationalisation, model/data coordination, drawing automation and environmental studies.

The earlier CV discussion also identified architectural project leadership at ADD Architecture Studio, NTPC Ecopark work at Studio Symbiosis, urban/affordable-housing work at Jana Urban Space Foundation, and Adyar river documentation after flooding. The precise personal scope of those projects was not resolved in this conversation. Do not invent responsibilities, results or GIS expertise from project names.

Prior personal projects can inform Multitude:

| Existing work | Potentially reusable lesson | Boundary |
|---|---|---|
| Cobra | Separate generation, evaluation and acceptance; preserve design intent; distinguish failed checks from unassessed requirements. | Inspect actual code and rights before reuse. Its panel and structural methods do not automatically solve urban massing. |
| Bonobo / VectorGS | Explicit grammar semantics, rule applicability, seeded generation, traces and meaningful negative results. | Equilibrium-informed structural growth is a methodological precedent, not a drop-in housing generator. |
| Noam | Versioned studies, assumptions, source records, reproducible evidence and result tracking. | Borrow the useful small contract; avoid making Multitude depend on an unrelated platform. |
| Radiation/shading work | Controlled comparisons and communicating environmental consequences. | Public or synthetic inputs and independent checks are still needed. |
| EHS / other web work | Possible frontend/backend implementation experience. | Actual comfort, ownership and deployment experience were not confirmed in the planning conversation. |

A pre-existing portfolio audit in this workspace describes Cobra, Bonobo and Noam in more detail. It is historical supporting material, not a current audit of Multitude. It also distinguishes real solvers from mock environmental arithmetic and rejected energy experiments. Do not import a mock evaluator or an unvalidated simulation and present it as an accepted physical method.

Use publishable personal code selectively. Preserve authorship, licences and attribution. Recreate employer-derived examples with public or synthetic data unless publication rights are clear. The pilot should demonstrate Vishnu's judgement without relying on confidential geometry or unverified claims about third-party work.

## 4. Intended user journey

The long-term workflow combines the user's original sequence with the later refinements:

1. Select a supported city. The first default is NYC, limited to a prepared study area.
2. Select building use and programme, such as residential, office or data centre. Distinguish this from spatial typology such as courtyard, slab or tower.
3. Inspect relevant planning/land-use zones and candidate sites, with source dates and unknowns visible.
4. Compare candidate sites using site constraints, context, access and available resource/infrastructure information.
5. Establish a brief and planning assumptions. Separate permitted capacity from what a design actually achieves.
6. Generate several architecturally distinct massing options through an authored rule system.
7. Preserve selected decisions, edit geometry or parameters, and regenerate only the adjustable parts.
8. Evaluate site-specific consequences, initially geometry and a bounded sun/shadow study.
9. Suggest passive design and external wall system strategies for a selected massing, potentially by orientation/elevation.
10. Bring preliminary structural and HVAC space/span assumptions into the concept. Later adapters can calculate and coordinate actual systems.
11. Compare options, record the selected direction and export an illustrated feasibility package.
12. Revisit upstream design choices when a downstream study exposes a problem or a useful opportunity.

Infrastructure proximity is an indicator. It does not establish utility capacity, availability, cost or permission to connect. Likewise, a public parcel is not automatically vacant, available for purchase or suitable for redevelopment.

## 5. Differentiation to demonstrate

The value should become visible in a specific design interaction, rather than a long feature list.

### Architectural authorship

Encode meaningful design operations, including extend, connect, split, open a passage, attach a component, step a roof and retain a court. Each operation should have explicit applicability conditions and consequences. The grammar should describe architectural intent that the user can understand and influence.

### Exploration followed by development

Expose two modes:

- **Explore alternatives:** discover different spatial organisations within a shared brief.
- **Develop this option:** refine a selected organisation while preserving chosen decisions.

A focused task and exploratory design are compatible. Use a narrow programme and bounded design space, while retaining genuinely different solutions.

### Connected disciplines

Example demonstration: the designer changes a floorplate's depth. Multitude updates area and envelope quantities, revisits any implemented span/depth/ventilation screening, and marks dependent studies for recalculation. It explains the changed findings. A module that is only an allowance or rule-of-thumb screen must retain that label.

### Design intent and repair

An earlier useful idea should remain part of the design engine: when a requirement changes, search for acceptable modifications while preserving locked buildings, a courtyard, entrance or frontage. Measure disruption to the starting option where useful. This is a capability within the wider feasibility workflow, not the entire product definition.

### Credible evidence

Keep an unchanged/manual baseline, a simple search baseline, failed candidates and computation times. Use declared evaluation budgets and a common brief. Report uncertainty and limits. A polished interface does not replace evidence that the rules and calculations are useful.

## 6. Project stages: RIBA-aligned decision support

Use RIBA as a workflow reference. It is not the local NYC planning or engineering code and does not imply that Multitude fulfils every professional service at a stage. Cross-disciplinary strategic input begins early and becomes more detailed over time.

| Stage | What Multitude helps decide | Proposed decision package |
|---|---|---|
| 0: Strategic Definition | Objectives, development scenarios, location, and possible adaptation versus new build. | Need, objectives, evaluation criteria and initial shortlist. |
| 1: Preparation and Briefing | Programme fit, site constraints, information quality and planning assumptions. | Site appraisal, agreed brief, assumptions and outstanding questions. |
| 2: Concept Design | Architectural organisation and plausible environmental/engineering strategies. | Generated concepts, comparisons, passive strategies, EWS alternatives and structural/services allowances. |
| 3: Spatial Coordination | Fit between architecture, structure, façade and services. | Coordinated grids, cores, service zones, envelope geometry and conflicts. |
| 4: Technical Design | Detailed system performance and assembly through validated specialist adapters. | Versioned technical studies and tool exchanges. |
| 5–7: Construction, Handover and Use | Later links to delivery, commissioning and measured feedback. | Future fabrication, as-built and operational information. |

Each decision package should retain the selected option, alternatives considered, supporting studies, source versions, explicit assumptions and unresolved questions. Revisiting an earlier stage should preserve history.

## 7. Software releases: separate from project stages

| Release | Working capability | Completion test |
|---|---|---|
| 0: Foundation and data proof | Repository, contracts, bounded data sample, manual references and UI composition. | A real parcel/context dataset and declared calculation contract can support the first experiment. |
| 1: Site and brief | NYC adapter, candidate selection, context, programme, planning inputs and source records. | Compare three prepared candidate sites and save/reload the appraisal. |
| 2: Architectural concepts | Two or three grammar families, editable parameters, locks, FAR/coverage and comparison. | Generate and develop meaningfully different concepts without losing preserved decisions. |
| 3: Integrated concept studies | Bounded solar evaluation, passive/EWS suggestions and simple structural/HVAC assumptions. | A relevant design change updates its metrics and invalidates or reruns dependent studies correctly. |
| 4: Engineering coordination | Actual grid/core generation, services zoning and more detailed façade studies. | Detect and resolve spatial conflicts between implemented systems. |
| 5: Energy and resources | PV, solar thermal, heating/cooling systems, storage and material-bank integration. | Compare supply and resource strategies against declared demand, space and operating assumptions. |

The application pilot is the bounded Release 1–3 demonstration. Release 0 is the immediate enabling milestone. It should not become a lengthy infrastructure project.

## 8. First pilot scope and boundaries

### Working scope

- One supported city and one small study area.
- Three prepared candidate parcels for site comparison.
- One working building use, provisionally residential, with a simple editable programme.
- Explicit planning inputs and a carefully bounded reviewed rules subset.
- Two or three massing families, beginning with two manually designed references.
- One authoritative geometry/metric backend.
- One bounded environmental evaluator, provisionally seasonal sun and shadow.
- A small authored catalogue of passive and external wall system strategies.
- Structural and HVAC allowances entered as declared assumptions initially.
- Saved studies, comparison, source/assumption visibility and a printable decision sheet.
- One complete reproducible demonstration that another person can use.

### Defer until justified

- Arbitrary worldwide city/site ingestion and a comprehensive zoning engine.
- General-purpose CAD/BIM editing, detailed internal dwelling design and automatic documentation of a complete building.
- Fully calculated wind, seismic, structural or HVAC design.
- Annual daylight certification, full energy modelling, CFD, thermal comfort validation and flood prediction.
- PV/solar thermal/heating systems, storage and live material-bank integration.
- A production account system, plugin marketplace and distributed computation platform.
- An agent interface, ML surrogate, reinforcement learning and an AI brief interpreter.
- Implementing grammar, WFC, aggregation and agents simultaneously.

Long-term modules should influence data contracts where necessary, but should not be built as elaborate empty frameworks.

## 9. NYC data plan and source handling

The preceding conversation recommended NYC based on publicly documented English-language lot, zoning and building datasets. It reported a successful PLUTO API query. This handoff has not repeated that query or revalidated current endpoints. Verify the sources before relying on them in code.

| Dataset/input | Intended role | First implementation checks |
|---|---|---|
| PLUTO / MapPLUTO | Lot attributes, land use, zoning references and FAR-related attributes; polygon geometry through an appropriate official source. | Confirm geometry availability, release date, identifiers, units, null conventions, field meanings and joins. Do not assume an attribute table itself supplies usable parcel polygons. |
| NYC Zoning GIS | Districts, overlays, special districts and relevant constraint geometry. | Verify current layers and applicability. A district polygon alone does not encode every planning condition. |
| NYC building footprints | Surrounding building geometry and available roof/ground elevation information. | Verify actual height/elevation semantics, units, survey dates, completeness and missing-value conventions. |
| Local weather / EPW | Seasonal screening and strategy applicability. | Select and record station, file origin, period, processing, timezone and distance/context relevance. No NYC weather file has yet been selected. |
| Köppen classification | Editable starting strategy priorities. | Record source/version and explain that classification does not replace local weather evaluation. |
| Terrain, trees, hazards | Later or selectively included constraints. | Only include what can be obtained and interpreted reliably within the chosen study area. |
| Utilities and renewables | Future screening inputs. | Keep network proximity, resource potential and confirmed service capacity as separate fields. |
| Reusable materials/components | Future inventory-driven design. | No verified live inventory is available. A declared imported inventory is a possible later starting point. |

Use a small, source-attributed cached dataset for reproducible development and an offline demonstration when redistribution terms permit. Keep raw data immutable; record each transformation and the processed-data version. Do not silently substitute synthetic data when a source fails. Synthetic fixtures are welcome when visibly labelled.

For NYC lot/context alignment, inspect identifiers and spatial joins rather than guessing. Do not assume that a tax-lot polygon by itself settles the applicable development site, planning entitlement or buildable envelope. Unsupported cases should be explicitly unassessed.

## 10. Units, geometry and planning calculations

The following are proposed implementation contracts. They need to be frozen before frontend and backend work diverge.

- Use SI units internally for engineering geometry and calculations. Convert source units explicitly and retain source metadata.
- Retain the source CRS. Transform into a suitable local projected CRS for distance and area calculations; use geographic coordinates for interchange/display where appropriate.
- Select the actual projected CRS after inspecting the data. Do not perform area, buffer or setback calculations on longitude/latitude degrees.
- Establish one height convention, distinguishing ground elevation, roof elevation and height above local ground.
- Define numerical tolerances in physical units. Record any geometry repair and prevent it from silently moving legal/site boundaries.
- Treat site boundary, exclusions, context objects and generated geometry as separate entities.

Proposed geometric definitions:

- **Site area:** area of the declared study boundary in the chosen metric CRS.
- **Gross floor area:** sum of the included floor polygons under an explicit geometric inclusion policy.
- **Geometric FAR:** geometric gross floor area divided by declared site area.
- **Ground coverage:** area of the union of relevant ground-level building footprints divided by declared site area.
- **Open ground:** the geometric remainder under a stated footprint policy. It is not automatically permeable, accessible or usable communal space.
- **Envelope quantities:** orientation-specific surfaces with a declared treatment of party walls, ground contact, roofs, openings and shared surfaces.

Separate permitted/planning capacity from achieved design quantities. Geometric GFA/FAR must not silently become a statutory planning calculation. Record jurisdiction, rule/source edition, area exclusions, source interpretation and unsupported conditions in the planning adapter.

The earlier São Paulo discussion used the distinction between gross area and local computable area as an example. Preserve the general lesson; do not carry Brazilian planning formulas into the NYC adapter.

## 11. Computational design engine

### Core approach

Begin with an authored grammar and a small aggregation system where a component kit is meaningful. The rule system should work from a shared design state rather than disconnected generated meshes.

Each design operation should declare:

1. The state and geometry it needs.
2. Applicability conditions and adjustable parameters.
3. Hard constraints and preserved decisions it respects.
4. Geometry/topology changes it can make.
5. A concise explanation and an operation record.
6. What must be evaluated again after the operation.

Initial examples include courtyard/perimeter arrangements and connected bars or clusters. These are candidates, not settled architectural solutions. Author two convincing manual references on the actual pilot site before choosing the full rule set.

### Locks and constraints

Distinguish fixed site constraints, user-locked decisions, hard requirements, soft preferences and uncertain inputs. A lock must be enforced by the generation/refinement process and verified afterward. Do not implement it as a visual marker only.

Useful controls include keeping a court, fixing an entrance, preserving a frontage, retaining one wing, opening a passage and changing permitted enclosure or floorplate depth. Maintain stable object identifiers so decisions can survive regeneration.

### Method choices

| Method | Candidate role | Adoption test |
|---|---|---|
| Design grammar | Architectural operations and their semantics. | Core method for the first generator. |
| Wasp-like aggregation | Assemble compatible components through connections and spatial guidance. | Use when construction-kit or modular-connection rules actually affect the result. |
| Wave Function Collapse | Complete a partially fixed modular/grid arrangement with local compatibility rules. | Add only if local completion is the difficult task; separately check whole-site access, counts and programme. |
| Agent-based modelling | Growth, movement or negotiation governed by local behaviour. | Add only when those behaviours are part of the design question. A shade-seeking heuristic is not a comfort model. |
| Parameter/search methods | Sample or improve options within a family. | Start with a simple reproducible baseline and a declared evaluation budget. |
| MAP-Elites / diversity archives | Retain useful options across spatial characteristics. | Later, if simple family sampling and a diverse shortlist are insufficient. |

### Evaluation and comparison

Keep generation, evaluation and acceptance as separate operations. Compare spatial alternatives at the same programme or show programme differences explicitly. Prefer a transparent list of metrics and constraints over an unexplained overall score.

Potential metrics include programme fit, floor area, coverage, usable shared space, declared solar exposure, envelope quantity, span/depth screening and disruption to a selected reference. Decide which are meaningful for the actual pilot before implementing them.

Record seeds, search budget, method version, constraint failures and runtime. Do not claim that an optimiser found a globally optimal solution.

**Critical distinction:** no acceptable option was found within a search budget is different from no acceptable option existing. A proof or exhaustive enumeration of a precisely defined finite space would be needed for the latter claim.

## 12. Climate, environmental and façade strategy

### Different inputs have different jobs

| Input | Intended influence |
|---|---|
| Köppen classification | Initial, editable strategy suggestions based on broad climate characteristics. |
| Local weather | Screening of relevant seasons, hours and operating conditions. |
| Solar geometry and obstructions | Actual orientation-dependent exposure and shadow calculations. |
| Programme and occupancy | When spaces are used, likely needs and the meaning of a performance target. |
| Site context | Neighbours, retained vegetation, exposure, access and other constraints. |
| Resource availability | Which components or systems are possible, with explicit quantities and availability. |

Do not map a Köppen label directly to a supposedly optimal envelope. It is a starting hypothesis. The user specifically mentioned courtyards, shading fins/canopies, thermal mass and Trombe walls. Keep them in the strategy vocabulary without recommending them indiscriminately.

### Rule structure

Every strategy should be stored as an inspectable rule with:

- Rule identifier, version, source and authorship/review state.
- Required inputs and applicability conditions.
- Proposed architectural or system action.
- Expected physical mechanism.
- Conflicting conditions and missing information.
- What has actually been calculated.
- The next check needed to substantiate the suggestion.

Use the explanatory chain: **conditions → action → mechanism → required check**.

| Strategy | Conditions to investigate |
|---|---|
| Fins, canopies and external screens | Orientation, solar angles during relevant hours, existing obstruction and desired seasonal solar access. |
| Courtyard, broken perimeter or divided massing | Enclosure, shared-space use, exposure, access and possible ventilation paths. |
| Exposed thermal mass | Temperature variation, ability to release stored heat, occupancy and envelope integration. Useful mass may be in floors or internal walls. |
| Trombe wall | Actual heating need, exposure, delivery timing and warm-season control. |
| Natural ventilation | Weather suitability, opening/flow assumptions, noise, air quality, security and operating constraints. |

These are screening questions to encode and validate, not project-specific design conclusions.

### First environmental evaluator

Use a bounded sun/shadow study, selected dates/hours and explicitly defined receiving surfaces or points. Record solar-position method, timezone/time convention, weather linkage if any, context geometry, sampling resolution and unknown context heights.

Distinguish direct geometric sun access, radiation-weighted exposure, daylight, energy demand and thermal comfort. Do not rename one as another. Annual daylight compliance, glare, comfort, ventilation performance and energy demand need their own methods and validation.

Check the solar evaluator against simple analytical geometries and an independent reference before using it to rank real design options. Use plausible context-height variations to identify whether a recommendation changes when input data is uncertain.

### External wall system output

EWS means external wall system. For a selected massing, compare a small number of authored strategies, potentially by elevation/orientation. A concept output could contain schematic layers, glazing/shading assumptions, relevant quantities, resource compatibility, applicability explanations and required further checks.

Do not claim that a concept strategy establishes thermal, fire, acoustic, moisture, structural or code compliance. Detailed assembly selection and verification are later capabilities. Use declared preliminary performance assumptions only when their sources and applicability are clear.

## 13. Structure, wind, seismic and building services

The user's long-term request includes seismic-area checks, wind/seismic actions, beam and core layouts, HVAC and eventually energy systems.

For the initial pilot, use explicit designer assumptions such as a preferred span range, floorplate-depth limit, core allowance or services-zone depth. A failed rule-of-thumb screen is a prompt to investigate; passing one is not proof of structural or HVAC adequacy.

Separate two future hazard capabilities:

1. **Site stage:** retrieve relevant hazard information and establish the applicable jurisdiction/code and missing inputs.
2. **Massing/system stage:** calculate preliminary actions using a dedicated, versioned and verified adapter.

An EPW file is not a substitute for structural design wind or seismic inputs. Hazard, action calculation and structural response are separate responsibilities. Do not migrate Brazilian code assumptions from the earlier São Paulo idea into NYC.

Later structure and services modules can generate grids, beams, cores, plant/service zones and routes, then report clashes and cause upstream revisions. Develop each method and its verification independently.

For later energy work, establish demand and occupancy assumptions, investigate demand reduction through architecture/envelope, then compare supply systems. PV, solar thermal, heat pumps or other heating/cooling systems, storage and heat reuse remain later studies.

## 14. Proposed technical architecture

The stack below is a starting recommendation from the conversation, not an installed or tested environment.

| Layer | Proposed choice | Responsibility |
|---|---|---|
| Frontend | React + TypeScript | Design actions, map/model inspection, controls, comparisons and explanation. |
| Geographic view | MapLibre | Site/context display and spatial interaction. Verify capabilities needed for the chosen view. |
| Geometry backend | Python + FastAPI | Authoritative generation, calculations, constraints and studies. |
| Geometry/coordinates | Shapely + pyproj | Planar geometric operations and explicit coordinate transformations. |
| Persistence | SQLite plus versioned JSON/geometry/results | Projects, revisions, runs, assumptions and reproducible snapshots. |
| Contract generation | One canonical schema with generated/checked client types | Prevent frontend/backend interpretation drift. |
| Agent interface | Later, using the same application operations | Orchestrate supported actions; never bypass checks. |

Rendering beyond map extrusions, package management, exact dependency versions, hosting and remote execution remain open. Select the minimum that supports the first demonstration. Avoid a deployment choice that forces the Python geometry backend to be faked or removed. If using a constrained hosting platform, validate backend support before adopting it.

### Three extension types

1. **Data adapters:** translate city sources, weather and future inventories into the shared model.
2. **Design methods:** generate or modify a design using grammars, aggregation or other justified methods.
3. **Study adapters:** evaluate an option and return metrics, findings, unresolved inputs and suggestions.

An adapter should state its version, input/output contract, supported scope, required data and assumptions. Start with explicit registered modules. A dynamic plugin marketplace or arbitrary code-loading system is unnecessary for the pilot.

### Dependency relationship

```mermaid
flowchart TD
    A["Versioned site and brief"] --> B["Design option revision"]
    B --> C["Geometry and planning metrics"]
    B --> D["Environmental studies"]
    B --> E["Structure and services assumptions"]
    D --> F["Envelope strategies"]
    E --> F
    C --> G["Comparison and decision package"]
    D --> G
    E --> G
    F --> G
    F -->|"Suggested revision"| B
```

Changing a relevant upstream input must invalidate dependent results. Treat input/source/assumption hashes and adapter versions as part of the study identity. Preserve older results as historical evidence, and label them stale for the new revision. Do not continue presenting them as current.

### Proposed shared model

| Entity | Minimum information |
|---|---|
| Project | Identifier, name, supported city/jurisdiction, stage, units and current decision package. |
| Site | Boundary, context, exclusions, entrances, CRS, datum conventions and source references. |
| SourceRecord | Provider, dataset/layer, source URL, licence/terms, version/date, retrieval time, transformation history and checksum where useful. |
| Programme | Use, target quantities/areas, occupancy assumptions and hard/soft requirements. |
| PlanningAssessment | Applicable rule subset, capacity inputs, geometric/planning distinctions, sources and unsupported conditions. |
| DesignOption | Identifier, parent/revision, method/seed, parameters, geometry references, locked objects and operation trace. |
| Constraint / Preference | Scope, target, units, priority, source and applicability. |
| ResourceInventory | Later, available components, quantities, dimensions, condition/location and availability date. |
| StudyRun | Adapter/version, exact input references/hashes, assumptions, execution state, results, checks and runtime. |
| Finding / Recommendation | Condition, action, evidence, applicability, unresolved inputs and next verification step. |
| DecisionPackage | Stage, options considered, selected option, supporting runs, rationale and open questions. |

Keep execution state and engineering assessment separate. For example, a computation may complete successfully while its constraints fail or its conclusions remain unassessed. Suggested assessment states include pass, fail, unassessed and not applicable. Freshness can be current or stale. None should be represented as a numeric zero or a single undifferentiated red/green status.

### Proposed repository shape

This is a suggested structure, not a scaffold already created:

```text
apps/web/                 frontend
services/api/             API boundary
packages/domain/          shared Python domain/geometry logic
packages/contracts/       schema and generated client contracts
adapters/data/            city, context and weather adapters
adapters/design/          grammar and aggregation implementations
adapters/studies/         metrics, solar and strategy evaluation
data/sample/              small licensed or synthetic fixtures
tests/                    geometric, integration and replay checks
docs/                     decisions, data register, scope and status
AGENTS.md                 shared agent working rules
CLAUDE.md                 Claude entry point into the same rules
```

Combine directories if they add no useful boundary. Avoid duplicating domain logic in the UI and backend. A frontend preview may be approximate, but it must be labelled and reconciled with the authoritative result.

## 15. Interface and visual language

The user's reference is Solemma's ClimateStudio website and diagram style. Carry over restraint and clarity, not brand assets or a literal copy.

Requirements:

- White background, generous whitespace and a clean desktop-first composition.
- Constant-width/monospaced type throughout, with legible sizes and spacing. Final font is open.
- Thin grey/black linework, pale context and restrained analytical colour.
- One clear analytical scale at a time, with consistent legends and units.
- A large map/plan/axonometric work area.
- Narrow brief/parameter controls, selection details and a persistent comparison tray.
- A stage selector and discipline views as the workflow grows.
- Direct architectural actions such as keep, connect, open, extend, explore and develop.
- A consistent visual language across screen, diagrams and exported decision sheet.

Use colour, labels and symbols together to distinguish proposals, retained geometry, changes and uncertainty. Status must not rely on colour alone. Prefer precise metric labels and short explanations to a crowded dashboard of arbitrary scores.

Show assumptions, source dates and calculation scope where they affect a decision. Technical implementation details belong in a suitable inspection/developer view, not in every product interaction.

## 16. Verification and portfolio evidence

Build verification around decisions and failure modes. Do not fill the project with tests that merely repeat implementation details.

### Minimum meaningful checks

- CRS/unit conversion and known area/length examples.
- FAR/coverage calculation on simple known geometries, including overlapping footprints and empty/invalid input handling.
- Setback/exclusion and geometry validity within the implemented planning scope.
- Missing values remain unknown rather than becoming zero heights, zero capacity or automatic passes.
- Locks survive regeneration and invalid operations are rejected with an explanation.
- A declared infeasible or unresolved case is shown honestly.
- Solar checks against analytical controls and an independent reference.
- Saved runs reload with the same inputs, sources, methods and compatible outputs.
- An upstream edit marks exactly the relevant study results stale or reruns them.
- Backend/frontend agreement on authoritative metrics and units.
- One complete user workflow, including comparison and export.

### Evaluation plan

Begin with one development site. The three candidate parcels can support site comparison; later use two sufficiently different sites to test transfer of the same rules. Do not claim transfer testing when all sites have been used to tune the method.

Compare against manually authored reference options and a simple reproducible sampler/search with the same evaluation budget. Record programme, constraint satisfaction, design disruption where relevant, environmental measures and runtime. Retain failures and sensitivity checks.

For a portfolio case study, aim to show:

1. A real design conflict and why it matters.
2. The architectural rules authored for it.
3. A transparent model, assumptions and where the data came from.
4. Useful alternatives and an understandable change in design.
5. Validation and a comparison with a baseline.
6. A limitation or failed approach and how it affected the method.
7. Feedback from one or two users completing the task.

Do not claim numerical improvements, novelty, certified performance or user success before they are observed. The distinctive contribution is the coherent design workflow and evidence of judgement.

## 17. First development milestone

The earlier conversation suggested an initial 8–12-hour foundation checkpoint. Treat this as provisional and revise after source inspection. Do not spend that period building a generic map platform or every adapter interface.

### M0: establish one trustworthy experiment

1. Inspect the destination repository and agent instructions. Preserve existing work and identify the actual execution environment.
2. Read this handoff, record working defaults and create a short status/task ledger.
3. Verify the NYC source endpoints and select one bounded study area with three plausible candidate parcels. Record why they are useful for testing, not just visually interesting.
4. Bring one usable parcel/context sample into the shared model, with units, dates, identifiers and source attribution.
5. Define the first programme and the supported planning subset. Use explicit assumptions if verified automation is not yet available.
6. Freeze the first geometry/metrics/result contract and agree on a few numerical control cases.
7. Author two reference massings and the small architectural rule vocabulary that distinguishes them.
8. Make a static screen composition using the agreed visual language.
9. Document the smallest next executable slice and revise the time estimate based on data and geometry findings.

### M0 acceptance

- The chosen data can be reproduced or loaded from a permitted, versioned sample.
- At least one actual site/context model can support correct geometric area calculations.
- Planning unknowns and data gaps are explicit.
- Two reference options illustrate the intended design task.
- Both agents agree on the input/output contract and the next small implementation task.

### First executable slice after M0

Load the prepared site, change one parameter in the browser, generate or update an option through the backend, display authoritative metrics, compare two options and save/reload a result. Then add the first environmental/EWS study. Keep this slice small enough to debug end to end.

### Planning estimates retained from the conversation

| Estimate | What it referred to | How to use it now |
|---|---|---|
| 8–12 hours | Initial data/geometry/rule foundation. | Provisional first checkpoint, subject to NYC data findings. |
| 60–90 hours total | Earlier prepared-site, grammar-led bounded exploration pilot. | Smaller previous scope; not the estimate for all of Multitude. |
| 90–140 focused hours | Later multi-site feasibility pilot with frontend/backend, massing and concept studies. | Most recent planning range, still unvalidated. Re-estimate after M0. |

Earlier 26–34-hour core and 30–40-hour demonstration estimates concerned substantially smaller concepts. They should not be reused as a promise for the current scope. No calendar deadline or commitment to a particular weekly effort has been set.

## 18. Codex and Claude collaboration

The user wants Codex and Claude to work together. This handoff prepares that workflow; it does not establish a live Claude connection or claim that both systems are currently running.

Use the repository as shared durable context. Both agents should read this document and the same AGENTS.md. CLAUDE.md should point to those instructions instead of creating a competing specification.

Suggested initial responsibilities:

| Responsibility | Initial owner | Other agent's contribution |
|---|---|---|
| Setup, integration and executable vertical slice | Codex | Claude reviews contracts, boundaries and relevant changes. |
| Architectural rule specification and data/assumption review | Claude | Codex tests implementability and integrates approved contracts. |
| Frontend, adapter or evaluator tasks | One named owner per task | The other implements an independent bounded task or reviews. |
| Shared schema changes | One assigned owner | Other agent reviews before dependent work changes. |
| Product priorities and architectural judgement | Vishnu | Both agents present concrete alternatives and evidence when a decision is needed. |

These roles are a starting division of work, not a restriction on either agent's capabilities.

### Working protocol

1. Give every active task a goal, acceptance criteria, owner, affected files and dependencies.
2. Agree on contracts before parallel implementation. Avoid simultaneous edits to the same files.
3. Use separate branches/worktrees when running both agents concurrently. In one working tree, coordinate file ownership explicitly.
4. Keep changes small and reviewable. The second agent reviews consequential geometry, physics or schema changes when practical.
5. Record implementation, checks actually run, findings, remaining uncertainties and the next task in docs/STATUS.md.
6. Record substantive decisions with context and consequences. Do not silently revise an agreed contract.
7. Update task status and source versions so a new session can resume without reconstructing chat history.
8. If there is no direct agent-to-agent channel, exchange repository task/review notes. Do not claim that the other agent has reviewed work it has not seen.

Do not invent local CLI commands, installed dependencies, API availability or test results. Inspect the real environment, choose versions deliberately and record reproducible setup once known.

## 19. Superseded directions and parked opportunities

These ideas were discussed and are retained for context. They are not current first-release commitments.

- **São Paulo:** originally attractive because of GeoSampa and related resources. Superseded by the user's request for English-language datasets. Do not continue that integration by inertia.
- **Build Brittany campus challenge:** a separate recruitment exercise about a 100 MW data-centre campus on brownfield land near 48.060095, -1.706889. It inspired the project but is not established as a requirement for the Computational Design Engineer role or the selected pilot site.
- **Data-centre plus runoff screening:** an earlier proposed package. The conversation moved toward authored design exploration and then holistic modular feasibility. Do not centre drainage now without a new reason.
- **Micro Living 2026:** discussed as an external housing brief with 25 homes for 50 residents. The quoted competition dates and requirements must be rechecked if pursued. Multitude is not currently a competition entry.
- **ESA EarthCODE Hackathon:** discussed as a geospatial/reproducibility opportunity. It does not determine the app scope, site or schedule.
- **ML and surrogates:** intentionally deferred. They need a validated expensive evaluator and meaningful evidence of benefit first.
- **Minimal-change design repair:** retain as an interaction/method within Multitude, rather than replacing the overall feasibility workflow.
- **Material reuse bank:** a promising future resource-driven design input. No live inventory, matching method or dataset has been verified.

## 20. Remaining questions and safe working defaults

Do not ask all of these at once. Resolve them at the point where they affect actual work.

| Open question | Working default / next action |
|---|---|
| NYC neighbourhood and parcels | Inspect a small official data sample and propose three useful candidates with a reason for selection. |
| First programme and spatial families | Provisionally residential; author two references before automating. Do not impose the old 25-home brief. |
| Time budget and application deadline | Keep M0 bounded; ask when choosing the next release commitment. |
| Code to reuse and publication rights | New small app; reuse only inspected, suitable and publishable pieces. |
| Programming comfort and division of work | Work from demonstrated repository capability; ask Vishnu where he wants to author/debug methods. |
| Exact climate/EWS knowledge sources | Start a small source-linked rule catalogue and identify rules needing specialist review. |
| Planning subset | Select after choosing actual sites and inspecting current official sources. |
| Reference evaluator | Choose a suitable independent solar check before making performance claims. |
| Test users | Identify one or two architects/designers once the first task is usable. |
| Hosting and final name | Defer until the first executable slice clarifies technical needs. |

Earlier unanswered background questions concerned where Vishnu had the most design ownership, the practical content of his urban/landscape work, recurring design frustrations, programming/product confidence, shareable project data and realistic time. Those can improve authorship later, but should not block repository/data setup.

## 21. Reference index and evidence status

These links were used or discussed in the preceding conversation. Their inclusion preserves the research trail. **This handoff does not certify that endpoints, job listings, product capabilities, dates or regulations remain current.** Reopen authoritative sources when implementing a dependency or using a claim in the public case study.

### Role and product references

- [Build Computational Design Engineer](https://build.inc/careers/computational-design-engineer)
- [Build's separate Product/Neofirm challenge](https://build.inc/careers/product-neofirm)
- [User's OXMAN job link](https://jobs.ashbyhq.com/oxman/ac3c9b96-3372-4ab2-bc82-a7e0454a20e5)
- [OXMAN Systems Architect page discussed earlier](https://www.oxman.com/job/systems-architect-ac3c9b96-3372-4ab2-bc82-a7e0454a20e5)
- [ClimateStudio visual reference](https://www.solemma.com/climatestudio)
- [Forma reference](https://www.autodesk.com/products/forma-site-design/overview)
- [TestFit reference](https://www.testfit.io/product/site-solver)
- [RIBA Plan of Work document used earlier](https://www.riba.org/media/sszn5kkt/2020ribaplanofworktemplatepdf.pdf)

### NYC and methods

- [PLUTO dataset](https://data.cityofnewyork.us/City-Government/Primary-Land-Use-Tax-Lot-Output-PLUTO-/64uk-42ks/about_data)
- [Zoning GIS dataset](https://data.cityofnewyork.us/City-Government/Zoning-GIS-Data-Geodatabase/mm69-vrje)
- [Building footprint metadata](https://github.com/CityOfNewYork/nyc-geo-metadata/blob/main/Metadata/Metadata_BuildingFootprints.md)
- [Wasp](https://github.com/ar0551/Wasp)
- [Wave Function Collapse](https://github.com/mxgmn/WaveFunctionCollapse)
- [Reynolds flocking paper](https://www.red3d.com/cwr/papers/1987/boids.html)
- [MAP-Elites paper](https://arxiv.org/abs/1504.04909)
- [Köppen-Geiger classification paper discussed earlier](https://www.nature.com/articles/s41597-023-02549-6)
- [EPW data dictionary reference used earlier, version-specific](https://bigladdersoftware.com/epx/docs/24-1/auxiliary-programs/energyplus-weather-file-epw-data-dictionary.html)
- [MapLibre](https://maplibre.org/maplibre-gl-js/docs/)
- [Shapely](https://shapely.readthedocs.io/en/stable/)
- [pyproj](https://pyproj4.github.io/pyproj/stable/)

### Strategy and earlier opportunities

- [Thermal mass reference](https://www.yourhome.gov.au/passive-design/thermal-mass)
- [IEA solar/passive systems reference used earlier](https://www.iea-shc.org/Data/Sites/1/publications/IEA-SHC-Task63-DB1.pdf)
- [Micro Living](https://volumezerocompetitions.com/micro-living-2026)
- [Earlier brief PDF](https://volumezerocompetitions.com/files/micro-living-2026-architecture-competition.pdf)
- [EarthCODE opportunity](https://esa-earthcode.github.io/2026-earthcode-hackathon/registration.html)

### User-provided and prior local material

- Uploaded CV filename: `CV_Vishnukumar Rajasekar.pdf`. The earlier discussion extracted architectural/urban experience from it and noted that it predates EOC. It is not bundled in this handoff.
- Uploaded thesis filename: `2020_04_Belmonte+Monteiro (1).pdf`. Earlier discussion described a comparison of 312 massing cases at constant FAR, followed by more detailed study of selected candidates in a New York context. Retain the controlled-comparison idea; read the actual thesis before citing its numbers, methods or conclusions in project work.
- [Thesis reference preserved from the conversation](https://chatgpt.com/library?file_id=libfile_eddcdb64251081919e2375bfbfad2c79&account_id=personal)
- Prior audit files present in the retiring workspace: `build-application-sources/REPORT.md` and `build-application-sources/APPENDIX.md`. Relevant reuse lessons are summarised above. They are not evidence that Multitude already exists.

External agents may not have access to authenticated links or the retiring workspace. Request the actual source file only when its contents are needed. Do not assume those files are bundled with this document.

## 22. Ready-to-use kickoff prompt

Paste this into the next Codex session after providing the handoff pack:

> Read docs/MULTITUDE_PROJECT_HANDOFF.md, AGENTS.md and docs/STATUS.md. This is my project-planning handoff. Use it as the baseline, preserving the distinction between my explicit requirements, proposed defaults and open decisions. I want Codex and Claude to collaborate through the same repository and task ledger. Start by inspecting the existing workspace and any newer instructions. Set up the minimum project foundation and execute milestone M0: verify a bounded NYC data sample, establish the shared site/programme/design/study contracts, choose a provisional residential experiment, and prepare two architectural reference options and a simple white/monospaced UI composition. Give Claude a concrete independent review/specification task through the shared notes if a live channel is unavailable. Keep the first release small, document assumptions, and proceed with reversible setup without re-asking settled questions. Re-estimate before expanding beyond the first milestone. Do not claim full zoning compliance, validated physical performance or a completed integration without evidence.

For Claude, begin with:

> Read CLAUDE.md, AGENTS.md, docs/MULTITUDE_PROJECT_HANDOFF.md, docs/STATUS.md and docs/TASKS.md. Coordinate with Codex through the same repository. First review the proposed data/geometry contracts and help specify the smallest architectural grammar and its manual reference options. Record assumptions, gaps and concrete acceptance criteria. Claim a bounded task before editing and avoid files owned by another active task. Review what actually exists; do not treat planned features as implemented.

The handoff pack includes shared agent instructions and initial status/tasks so both systems can begin from the same record.
