# Printsys architecture

## Overview

Printsys is a web application for managing printing inventory. Users access it
through a browser to manage items and suppliers, record stock deposits and
withdrawals, and view inventory history and reports.

The application is built with Python and Django and uses PostgreSQL for data
storage. Its user interface, inventory functions, reporting, and access control
are delivered together as one application.

| Service | Role |
| --- | --- |
| [Printsys](https://printsys.applikuapp.com/) | Production application accessed by users |
| [GitHub repository](https://github.com/janlajara/printsys) | Stores the application source code |
| Appliku | Manages application deployment |
| DigitalOcean | Provides the hosting infrastructure |
| PostgreSQL | Stores application data |

## Architecture at a glance

```mermaid
flowchart LR
    Users[Users] -->|HTTPS| App[Printsys web application]
    subgraph Hosting[DigitalOcean hosting]
        App
    end
    App --> Database[(PostgreSQL)]
    App -. Optional sign-in integration .-> Microsoft[Microsoft identity services]
    GitHub[GitHub source repository] -. Source for deployment .-> Appliku[Appliku]
    Appliku -->|Manages deployment| App
```

DigitalOcean is the confirmed hosting provider. The database's exact hosting
location and the deployment trigger still need confirmation. Microsoft sign-in
is supported by the code; its use in production has not been confirmed.

## Main components

| Component | Responsibility |
| --- | --- |
| Web interface | Provides inventory screens, forms, dashboards, and reports in the browser. |
| Application | Handles user requests, access permissions, inventory operations, and reporting. |
| Database | Stores users, roles, items, categories, suppliers, and stock movements. |
| Identity integration | Supports local account sign-in and optional Microsoft single sign-on. |

Inventory balances are derived from recorded deposits and withdrawals. Movement
history supports stock reporting and supplier summaries. User accounts and roles
control access to application functions.

## How the system is used

1. A user opens Printsys in a browser and signs in.
2. The application retrieves inventory information from the database and displays
   the relevant screens and reports.
3. When the user records a deposit or withdrawal, the application validates and
   saves the stock movement.
4. Inventory balances and reports reflect the recorded movements.

## Hosting and deployment

The source code is maintained in GitHub. Appliku manages deployment of the
application to DigitalOcean, where users access it through the production URL.
The exact branch and whether deployments run automatically or manually remain to
be confirmed.

Appliku provides tools for Git-based deployment, HTTPS, application processes,
and operational management. These are platform capabilities; the settings enabled
for Printsys depend on its deployment configuration. See the
[Appliku platform overview](https://appliku.com/).

## Local development

Developers can run Printsys locally using Docker Compose. The local environment
includes the application, PostgreSQL, and an optional Nginx web proxy. Database
data persists in a Docker volume across container restarts.

Setup and startup commands are documented in the [README](../README.md).

## Operational details to confirm

The high-level hosting arrangement is established. The following operational
information can be added when available:

- Database hosting and backup arrangements.
- Deployment branch and automatic or manual deployment process.
- Monitoring, alerts, and recovery procedures.
- Whether Microsoft single sign-on is enabled in production.
