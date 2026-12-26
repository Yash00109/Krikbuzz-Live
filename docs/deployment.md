# Deploy on Render

The root `render.yaml` proposes one paid Python web instance and a separate paid PostgreSQL 17 instance in Singapore. The database accepts internal connections. Render supplies the internal `DATABASE_URL` and listening `PORT`. Render's free web instance sleeps after idle periods, which conflicts with the future always-live demo. Review current charges for both resources and storage in the workspace before applying. [Blueprint reference](https://render.com/docs/blueprint-spec) · [Free instance limits](https://render.com/docs/free)

## Provision and verify

1. Use a Render workspace with resource-creation permission, billing approval and access to the project's GitHub repository. Once the Blueprint is on the deployment branch, choose **New → Blueprint**, select the repository and branch, inspect the plan and apply.
2. Check the pre-deploy log for the baseline and authentication migrations. The command runs both idempotent SQL files in order using Render's PostgreSQL client. In the running web service's shell, use the command below to verify the service can reach the database. Record both versions and their timestamps. [Native runtime tools](https://render.com/docs/native-runtimes)

   ```sh
   psql --dbname="$DATABASE_URL" -X -w -At -v ON_ERROR_STOP=1 -c 'SELECT version, applied_at FROM public.schema_migrations ORDER BY version'
   ```

3. From outside Render, run `curl.exe -i https://<assigned-service-host>/api/health`. Record the URL, HTTP 200 and exact JSON object `{"status":"ok"}`. The health route checks only the API process.
4. Redeploy the web service and repeat the SQL query. Compare the original timestamps. To verify persistence across a managed database restart, restart the assessment database during an authorized test window and repeat the query again.
5. Render documents inbound WSS for web services. Once the match socket exists, verify a public handshake, delivery and ordered reconnect through that endpoint. Once the simulator exists, observe stored delivery timestamps during an idle interval longer than 15 minutes and across a restart. Check delivery gaps, sequence continuity and single ownership during deploy overlap. These are separate tests from HTTP health. [WebSockets on Render](https://render.com/docs/websocket)
