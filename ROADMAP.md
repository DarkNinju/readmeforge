# Roadmap

Ideas for the next versions. Nothing here is implemented yet.

> Done since the first version: more ecosystems (PHP, Ruby, .NET), nested `.gitignore`
> files, custom templates, and the `update` command.

## V2

- **`--ai` option**: improve the project description (and fill the TODO sections) with an LLM.
  The API key is provided by the user; it is opt-in, so the default mode stays 100 % offline.
- **More detection**:
  - Docker (`Dockerfile`, `docker-compose.yml`) -> build and run instructions.
  - Environment variables (`.env.example`) -> a configuration table.
  - CI (`.github/workflows`, GitLab CI...) -> status badges.

## Ideas

- More ecosystems: PHP (Composer), Ruby (Bundler), .NET, Kotlin/Swift, C/C++ (CMake).
- Monorepo support (one section per workspace package).
- Nested `.gitignore` files in the project tree.
- More languages for the generated README (Spanish, German...).
- Custom user templates (`--template path/to/file.md.j2`).
