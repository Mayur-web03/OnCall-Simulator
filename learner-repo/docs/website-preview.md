# Website preview

The static preview runs fictional checkout calculations in the visitor's browser. It has no shared database, live incident, or facilitator session. Notes remain in browser storage. It is a learning preview, not the full local simulator.

## Vercel

Connect a Git repository containing the learner project. Set the project root to the directory containing vercel.json. Choose Other as the framework. The configuration builds public/index.html with Python 3 and publishes public. Review the deployment and usage plan before deploying.

## Render

Create a Static Site from the learner project repository. Set Root Directory to the directory containing scripts and app. Set Build Command to `python3 scripts/build-preview.py` and Publish Directory to `public`. The render.yaml blueprint is also available if learner-repo is the repository root. Review the plan before deploying.

## Local preview build

Run `python scripts/build-preview.py` from learner-repo. Open public/index.html in a browser. This build requires Python 3 and no third-party packages.

## Sharing

Keep facilitator-repo and the builder specification out of the uploaded repository. The static preview does not expose a live shop backend. A hosted multi-user simulator requires a separate design for isolated learner sessions, persistent state and hosting costs.
