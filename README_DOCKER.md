# Run the whole project with Docker

## One-time setup
1. Make sure Docker Desktop is running (whale icon, "Engine running").
2. Copy your `.env` to a new file called `.env.docker` (same folder):
       copy .env .env.docker
3. Open `.env.docker` and change ONLY the MySQL host line (whatever name your src/db.py reads, for example
   MYSQL_HOST=localhost) so that its value is:
       host.docker.internal
   Inside a container, `localhost` means the container itself, not your laptop.
   Keep `.env` unchanged, so running without Docker still works.
4. `.env.docker` holds your password: never commit it (it is in .dockerignore; add it to .gitignore too).

## Start
    docker compose up --build
- Website : http://localhost:5173
- API docs: http://localhost:8000/docs
- Health  : http://localhost:8000/api/health   (database / model_file / mlflow should be ok: true)

## Stop
    Ctrl+C   then   docker compose down

## If the database shows ok: false
MySQL on your laptop probably only accepts connections from "localhost". A container connects from another address.
In MySQL Workbench run (choose your own password):
    CREATE USER 'dam_app'@'%' IDENTIFIED BY 'choose-a-password';
    GRANT SELECT, INSERT, UPDATE, CREATE ON your_database_name.* TO 'dam_app'@'%';
    FLUSH PRIVILEGES;
Then put that user and password in `.env.docker`.

## What is inside
- `Dockerfile`            backend image (Python + FastAPI). Code only; data/models/mlflow.db are mounted from your folders.
- `frontend/Dockerfile`   builds the React site, serves it with nginx.
- `docker-compose.yml`    starts both and wires the folders and ports.
