# Shared working instructions for Multitude

These instructions apply to Codex, Claude and any other coding assistant working in this project. Follow the user's newer instructions and applicable environment rules. Read existing repository instructions before merging this file into an established project.

## Read before acting

1. docs/MULTITUDE_PROJECT_HANDOFF.md for product context and scope.
2. docs/STATUS.md for actual progress, blockers and next steps.
3. docs/TASKS.md for ownership and acceptance criteria.
4. Existing repository setup, architecture and decision records, if present.

The handoff distinguishes explicit user requirements, proposed defaults, deferred work and open questions. Preserve those distinctions. Do not turn earlier suggestions into mandatory features or describe planned work as implemented.

## Product direction

- Multitude is a modular feasibility and design tool spanning site, urban/architectural design, environmental strategy and later façade/structural/services coordination.
- Build a bounded end-to-end workflow in stages. The first working default is a small NYC study area and a provisional residential programme.
- The tool works independently of a future agent. Do not start with an agent, ML system or plugin marketplace.
- Author architectural rules and usable design interactions. Preserve locked decisions and support both exploration and development of a selected option.
- Keep the interface white, restrained, monospaced and diagram-focused.
- PV, solar thermal, heating systems and detailed engineering remain later modules unless the user changes scope.

## Numerical and evidence discipline

- Keep authoritative geometry and calculated results in the backend.
- Declare units, CRS, geometry/height conventions, tolerances and calculation scope.
- Preserve source dates, versions, licences, assumptions and transformation history.
- Separate geometric area ratios from statutory planning calculations and permitted capacity from achieved design quantities.
- Separate missing data, failed checks, unassessed conditions, execution errors and stale results.
- Unknown values must not silently become zero or a successful check.
- Distinguish rules of thumb, geometric screens and validated physical calculations.
- Do not report a search failure as proof that no feasible design exists.
- Record reproducible inputs, method versions, seeds where applicable and results.
- Recompute or mark dependent studies stale when relevant inputs change.
- Verify consequential geometry/physics with meaningful controls and independent references where appropriate.
- Do not claim performance improvements, code compliance, review completion or test success without actual evidence.

## Codex and Claude coordination

- Use the repository as the shared record. Do not maintain conflicting private specifications.
- Claim a task before editing. Each task needs an owner, goal, files, acceptance criteria, dependencies and review status.
- One active owner per file or tightly coupled area. Use separate worktrees/branches for concurrent work when available.
- Agree on shared contracts before dependent frontend/backend work proceeds.
- Prefer small patches and coherent commits. Do not reset, overwrite or delete another contributor's work to resolve a conflict.
- Review important geometry, physics and contract changes through the other agent when practical. Record what was actually reviewed.
- If direct communication is unavailable, leave a concrete task or review note with input files and expected output. Never imply a live connection exists without one.
- Before ending a session, update STATUS.md and TASKS.md with changes, checks, decisions, unresolved issues and the next action.

Suggested initial roles are Codex for setup/integration and Claude for architectural rule specification and contract review. Assign implementation tasks by clear ownership, not model stereotypes.

## Scope and delivery

- Inspect the actual environment and current git state before scaffolding or selecting dependencies.
- Use the smallest architecture that supports the next executable slice.
- Verify current external documentation and source data when implementation depends on it.
- Preserve reusable public/personal methods with attribution. Do not copy confidential employer data or infer publication rights.
- Test relevant failure modes. Do not add tests solely to repeat trivial implementation details.
- Ask only focused questions that materially block progress or alter effort. Proceed with documented reversible defaults.
- Update substantive decisions in the project's decision record once established.
- Do not invent CLI availability, credentials, working endpoints or deployment success.

## Communication

Use concise, concrete language. Explain what changed, why, how it was checked and what remains uncertain. Avoid inflated novelty or engineering claims. The user's writing preference is to avoid em dashes.
