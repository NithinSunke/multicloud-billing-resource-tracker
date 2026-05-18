# Multi-Cloud Tracker Architecture Diagram

This document captures the current high-level architecture of the application.

## Current Architecture

```mermaid
flowchart LR
    U[User / Cloud Ops Team]

    subgraph FE[Frontend]
        NG[Angular SPA<br/>Dashboard / Workspace / Accounts / Login]
    end

    subgraph BE[Backend]
        API[FastAPI REST API<br/>Auth / Cloud Accounts / Resources / Costs / Dashboard / Recommendations]
        JOB[Discovery Job Orchestration<br/>Async job tracking / recovery / progress]
        SVC[Service Layer<br/>Auth / Resource / Cost / Analytics / Recommendations]
    end

    subgraph DATA[Platform Data Layer]
        ORCL[(Oracle Database<br/>Users / Accounts / Resources / Costs / Discovery Runs / Recommendations)]
        REDIS[(Redis<br/>Infra connectivity / cache support)]
    end

    subgraph CLOUD[Cloud Providers]
        AWS[AWS APIs]
        AZ[Azure APIs]
        GCP[GCP APIs]
        OCI[OCI APIs]
    end

    U --> NG
    NG -->|HTTPS / REST| API
    API --> JOB
    API --> SVC
    JOB --> SVC
    SVC --> ORCL
    SVC --> REDIS
    SVC -->|Direct discovery / cost collection| AWS
    SVC -->|Direct discovery / cost collection| AZ
    SVC -->|Direct discovery / cost collection| GCP
    SVC -->|Direct discovery / cost collection| OCI
```

## Current Request and Data Flow

```mermaid
sequenceDiagram
    participant User
    participant UI as Angular UI
    participant API as FastAPI
    participant Jobs as Job Service
    participant Resource as Resource/Cost Services
    participant Cloud as Cloud Provider APIs
    participant DB as Oracle

    User->>UI: Sign in and open dashboard
    UI->>API: Call auth, dashboard, account, resource APIs
    API->>DB: Read users, accounts, resources, costs, recommendations
    DB-->>API: Stored platform data
    API-->>UI: Dashboard and workspace responses

    User->>UI: Trigger resource discovery
    UI->>API: POST discover
    API->>Jobs: Enqueue / track discovery job
    Jobs->>Resource: Start provider discovery
    Resource->>Cloud: Query AWS / Azure / GCP / OCI
    Cloud-->>Resource: Raw inventory and cost data
    Resource->>DB: Persist normalized resources and run history
    Jobs->>DB: Update progress and job status
    UI->>API: Poll job status
    API->>DB: Read job state and latest inventory
    API-->>UI: Progress + results
```

## Main Components

- Angular frontend for login, account onboarding, dashboard, and workspace views.
- FastAPI backend exposing versioned APIs under `/api/v1`.
- Service layer handling authentication, discovery, cost ingestion, analytics, and recommendations.
- Oracle as the system of record for users, cloud accounts, resources, costs, jobs, and recommendations.
- Redis for infrastructure support and runtime connectivity checks.
- Direct provider integrations for AWS, Azure, GCP, and OCI discovery/cost collection.
- Job orchestration for async discovery progress, recovery, and status tracking.
