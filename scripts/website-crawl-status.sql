-- Aggregate attempt outcomes over the last hour. Retries count separately.
WITH outcomes AS (
    SELECT count(*) AS attempts,
           count(*) FILTER (WHERE error_code='fetch_timeout') AS timeouts
    FROM ai_kb_url_job_events
    WHERE recorded_at >= now()-interval '1 hour'
      AND stage IN ('retry','failed','ready')
), backlog AS (
    SELECT count(*) FILTER (WHERE state='queued') AS queued,
           count(*) FILTER (WHERE state='running') AS running,
           count(*) FILTER (WHERE stage='paused') AS paused,
           count(*) FILTER (WHERE website IS NOT NULL) AS website_jobs,
           count(*) FILTER (WHERE lease_until<=now()) AS expired,
           greatest(0,extract(epoch FROM now()-min(due_at)
               FILTER (WHERE state='queued' AND stage!='paused')))::bigint AS lag_seconds
    FROM ai_kb_url_jobs WHERE state IN ('queued','running')
)
SELECT backlog.*, outcomes.*,
       round(100.0*timeouts/nullif(attempts,0),2) AS timeout_percent
FROM backlog CROSS JOIN outcomes;
