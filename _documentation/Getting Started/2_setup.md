# Development setup

Create a local environment from `.env.example` and supply development-only
credentials. Reuse the Compose project name to keep the existing volumes.
See the [runtime guide](../Operations/python_runtime.md) for the local issuer,
database role, and optional crawler.

Run the test suites. Each target installs its locked Python dependencies.

```sh
make test-backend
make test-rag
```

## Start the local stack

Provision the local issuer, apply the schema migrations, and set up the runtime
grants. Run `make up` from the repository root to start the development stack
with its dedicated Temporal queues.
