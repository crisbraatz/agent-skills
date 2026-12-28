# Domain-Agnostic Interview Protocol

Conduct this interview in the **user's preferred language** (automatically matching the language of the user's prompt unless they ask for another language). Translate all resulting structured artifacts (skill name, blueprint, coverage area IDs, descriptions) into **English**.

## Objective

Establish a clear, unambiguous **Domain Blueprint** and **100% Target Coverage Matrix** before starting any research, regardless of whether the target skill is for software engineering, brand identity, legal compliance, product management, finance, or any other discipline.

## Step 1: Extract Known Context

Before asking questions, inspect the user's initial request to avoid re-asking already answered items. Identify any gaps across the six required dimensions:

1. **Purpose & Outcome**: What concrete tasks, decisions, or deliverables should the generated skill enable an agent to perform reliably?
2. **Scope Boundaries**: What is explicitly in scope vs. out of scope? (Prevents bloated, unfocused skills.)
3. **Target Domain Areas (Coverage Matrix)**: Which distinct areas, subdomains, workflows, or competencies must be covered to achieve 100% coverage for this skill's purpose?
   - Propose a concrete initial list of areas based on the user's goal so the user can confirm, add, split, or trim areas quickly.
4. **Activation Triggers**: In what situations or user prompts should the generated skill activate?
5. **Destination & Skill Name**:
   - Destination directory where the generated skill folder will be written.
   - English lowercase kebab-case skill name (e.g., `dotnet-architecture`, `brand-identity-system`).
6. **Optional Starting Hints**: Specific technologies, versions, frameworks, methodologies, or official authorities the user wants prioritized. (Remind the user that any hinted source is still subject to the strict 4-criterion curation policy and static security scan.)

## Step 2: Run Focused Discovery Questions

- Ask concise, structured questions in the user's language covering only missing or ambiguous dimensions.
- Group related questions into a single turn when possible.
- Do not proceed to research until the user confirms the **Target Domain Areas** and **Destination / Skill Name**.

## Step 3: Produce the English Domain Blueprint (Internal Working Spec)

Synthesize the confirmed answers into an internal English blueprint (kept in working context; never saved inside `skill-architect/`):

```json
{
  "skill_name": "brand-identity-system",
  "destination": "/path/to/skills/brand-identity-system",
  "purpose": "Guide agents in building and auditing cohesive brand identity systems.",
  "trigger_contexts": [
    "Creating brand guidelines, visual identity systems, or typography/color palettes",
    "Auditing brand consistency across digital assets"
  ],
  "out_of_scope": [
    "Trademark legal filing",
    "Paid advertising media buying"
  ],
  "coverage_areas": [
    {
      "id": "brand-strategy-positioning",
      "title": "Brand Strategy and Positioning",
      "required_capabilities": [
        "Define brand architecture, positioning statements, and voice attributes"
      ]
    },
    {
      "id": "visual-identity-foundations",
      "title": "Visual Identity Foundations",
      "required_capabilities": [
        "Establish logo usage rules, color systems, typography hierarchy, and grid principles"
      ]
    }
  ]
}
```

### Coverage Area Design Rules

- Every area `id` must be ASCII lowercase kebab-case (`^[a-z0-9]+(-[a-z0-9]+)*$`).
- Focus the Coverage Matrix strictly on **core competencies of the target domain** — do not create separate coverage areas for generic filesystem/shell/version-control mechanics that agents already know, which would invite off-domain utility documentation into `manifest.json`.
- Each area should map cleanly to a cohesive, independently loadable module in `<destination>/references/<area-id>.md` (or a small group of closely related areas when appropriate) so the generated skill activates only what each task needs.
- Keep areas mutually distinct to minimize overlap and redundant context loading.
