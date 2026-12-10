# devrun

devrun opens an interactive shell inside your web application, the way `rails console` or Django's `shell_plus` do, but for async Python frameworks, starting with FastAPI. It boots the app's lifespan without a server, puts your models, settings, services and database sessions in the namespace, and runs every `await` on the same event loop that created your connection pools. A rollback sandbox and a read-only production mode keep exploratory sessions from changing data you didn't mean to change.

The project is at an early stage. See the [roadmap](ROADMAP.md) for what is planned and in what order, and the [v1 design](design/devshell-v1-design.md) for the reasoning behind it.
