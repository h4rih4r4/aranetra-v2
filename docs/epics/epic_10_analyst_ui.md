# Epic 10 — Analyst UI

## Status
📝 DESIGN REVIEW

## Goal
Provide a graphical user interface for security analysts to interact with the Aranetra platform, visualize automated investigations, and review MITRE ATT&CK mappings using the Epic 9 REST API.

## Background and Context
With the completion of Epic 9 (v0.9.0), the Aranetra backend exposes a fully functional REST API capable of ingesting raw alerts and serving comprehensive investigation narratives, evidence timelines, and MITRE mappings. However, interacting with raw JSON endpoints is not viable for security operations. Epic 10 introduces a frontend interface to bridge this gap, bringing the platform to a v1.0.0 "ready for triage" state.

## Problem Statement
Security analysts lack a unified visual dashboard to effectively triage and review the automated investigations produced by Aranetra. Tracing evidence timelines, evaluating AI-generated attack stories, and understanding MITRE ATT&CK confidence mappings currently requires manual API queries, which hinders rapid incident response.

## Proposed Architecture
- **Technology Stack**: React (Next.js or Vite), TypeScript, Tailwind CSS.
- **Data Fetching**: React Query (TanStack Query) for declarative API fetching, caching, and loading state management.
- **Integration**: Communicates exclusively via the Epic 9 REST API (`POST /investigations`, `GET /investigations/{id}/*`).
- **Authentication**: Static API key injected via environment variables or a simple UI prompt (`X-API-Key` header).
- **Deployment**: Static site generation (SSG) or standard SPA, served alongside the backend or via a dedicated web server.

## Screens and Workflows

### 1. Investigation Entry / Trigger
- **Workflow**: Analyst inputs a raw alert payload to trigger a new investigation, or enters an existing Investigation ID to review it.
- **UI Elements**: 
  - JSON input area for raw Wazuh alerts (`POST /investigations`).
  - Search bar for existing UUIDs.

### 2. Investigation Dashboard (Detail View)
- **Workflow**: Analyst reviews the holistic output of the Aranetra pipeline.
- **UI Elements**:
  - **Attack Story Panel**: Displays the AI-generated narrative, overall severity, and confidence.
  - **Reasoning Drawer**: Expandable section detailing the AI's logic (`StoryReasoning` entries).

### 3. Timeline Visualization
- **Workflow**: Analyst traces the chronological sequence of events that led to the incident.
- **UI Elements**:
  - Vertical timeline component ordered by `sequence_order`.
  - Displays evidence type, timestamp, and key entities (Host, User, Process).

### 4. MITRE ATT&CK Mapping View
- **Workflow**: Analyst assesses the tactical objectives of the attacker.
- **UI Elements**:
  - Visual cards or a mini-matrix highlighting mapped technique IDs, descriptions, and confidence levels.

### 5. Raw Evidence Inspection
- **Workflow**: Analyst performs a deep dive into specific telemetry.
- **UI Elements**:
  - Data table/list showing the raw extractor output attached to the timeline.

## MVP Scope (v1.0.0)
- Single Page Application (SPA) connecting to the local FastAPI backend.
- UI to create an investigation (paste JSON) or load by ID.
- Display Attack Story, Reasoning, Timeline, and MITRE mappings.
- Read-only data presentation (no mutating existing stories).

## Out-of-Scope Items
- Backend architecture or schema changes.
- Complex authentication systems (OAuth/SAML).
- Investigation list/queue view (requires a new backend endpoint with pagination, deferred to later).
- Real-time websockets/streaming updates.
- Editing or overriding the AI narrative.

## Risks
- **CORS Configuration**: The FastAPI backend must be updated to explicitly allow CORS requests from the frontend development server.
- **Endpoint Limitations**: The lack of a `GET /investigations` list endpoint in Epic 9 forces analysts to know the specific UUID or trigger a new one.
- **TD-09 Limitation**: The timeline projection lacks ephemeral `cluster_ids`, meaning the UI cannot group timeline events by their original correlation clusters.

## Milestones
1. **Phase 1: Foundation & Scaffolding**
   - Initialize React project, configure Tailwind, setup React Query and Axios/Fetch client with API Key injection.
2. **Phase 2: Ingestion & Routing**
   - Implement Alert JSON ingestion view and routing to investigation detail views.
3. **Phase 3: Core Visualizations**
   - Implement Attack Story overview, MITRE mapping cards, and Reasoning drawers.
4. **Phase 4: Timeline & Evidence**
   - Build the chronological timeline component and raw evidence inspection view.
5. **Phase 5: Polish & Stabilization**
   - Handle loading states, API errors (404, 401), and responsive styling.
