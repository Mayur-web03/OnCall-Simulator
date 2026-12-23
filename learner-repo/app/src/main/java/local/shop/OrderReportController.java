package local.shop;

import java.time.Instant;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

@RestController
public class OrderReportController {
    private final JdbcTemplate jdbc;

    public OrderReportController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public record Bucket(long startEpochSeconds, long orders, long revenueCents) {}
    public record Report(String range, long bucketSeconds, List<Bucket> buckets) {}

    @GetMapping("/api/reports/orders")
    public Report orders(@RequestParam(name = "range", defaultValue = "1h") String range) {
        long seconds = switch (range) {
            case "15m" -> 75;
            case "1h" -> 300;
            case "24h" -> 7200;
            default -> throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Unsupported range");
        };
        long now = Instant.now().getEpochSecond();
        long current = Math.floorDiv(now, seconds) * seconds;
        long cutoff = now - 12 * seconds;
        long start = Math.floorDiv(cutoff, seconds) * seconds;
        long end = current + seconds;
        String sql = """
            SELECT CAST(FLOOR(EXTRACT(EPOCH FROM created_at) / ?) * ? AS BIGINT) AS bucket,
                   COUNT(*) AS orders, COALESCE(SUM(total_cents), 0) AS revenue
            FROM orders
            WHERE created_at >= (to_timestamp(?) AT TIME ZONE 'UTC')
              AND created_at < (to_timestamp(?) AT TIME ZONE 'UTC')
            GROUP BY 1 ORDER BY 1
            """;
        Map<Long, Bucket> found = new HashMap<>();
        jdbc.query(sql, rs -> {
            Bucket b = new Bucket(rs.getLong("bucket"), rs.getLong("orders"), rs.getLong("revenue"));
            found.put(b.startEpochSeconds(), b);
        }, seconds, seconds, cutoff, now + 1);
        List<Bucket> buckets = new ArrayList<>();
        for (long t = start; t < end; t += seconds) {
            buckets.add(found.getOrDefault(t, new Bucket(t, 0, 0)));
        }
        return new Report(range, seconds, buckets);
    }
}
