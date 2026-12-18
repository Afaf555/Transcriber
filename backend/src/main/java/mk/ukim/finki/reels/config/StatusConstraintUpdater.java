package mk.ukim.finki.reels.config;

import mk.ukim.finki.reels.model.enums.VideoStatus;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.SmartInitializingSingleton;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.Arrays;
import java.util.stream.Collectors;

/**
 * Hibernate creates a CHECK constraint with the enum values when the table is first made,
 * but ddl-auto=update never changes it. Without this, a new status (e.g. DOWNLOADING)
 * cannot be saved in an existing database. Runs after Hibernate's schema update and before
 * the server accepts requests; safe to run on every start.
 */
@Component
public class StatusConstraintUpdater implements SmartInitializingSingleton {

    private static final Logger log = LoggerFactory.getLogger(StatusConstraintUpdater.class);

    private final JdbcTemplate jdbcTemplate;

    public StatusConstraintUpdater(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    @Override
    public void afterSingletonsInstantiated() {
        String values = Arrays.stream(VideoStatus.values())
                .map(s -> "'" + s.name() + "'")
                .collect(Collectors.joining(", "));
        jdbcTemplate.execute("ALTER TABLE video_jobs DROP CONSTRAINT IF EXISTS video_jobs_status_check");
        jdbcTemplate.execute("ALTER TABLE video_jobs ADD CONSTRAINT video_jobs_status_check CHECK (status IN ("
                + values + "))");
        log.info("video_jobs_status_check: {}", values);
    }
}
