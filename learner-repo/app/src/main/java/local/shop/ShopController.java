package local.shop;
import java.sql.SQLException;
import java.time.Instant;
import java.util.concurrent.atomic.AtomicLong;
import java.util.List;
import java.util.Map;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;
import org.springframework.http.ResponseEntity;
import org.springframework.dao.DataAccessException;
import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

@RestController
public class ShopController {
    private static final Logger log = LoggerFactory.getLogger(ShopController.class);
    private final JdbcTemplate jdbc;
    private final DiscountService discounts;
    private final Counter success;
    private final Counter failure;
    private final AtomicLong firstFailure = new AtomicLong();
    private final AtomicLong failedOrders = new AtomicLong();
    public ShopController(JdbcTemplate jdbc, DiscountService discounts, MeterRegistry meters) {
        this.jdbc = jdbc; this.discounts = discounts;
        success = meters.counter("shop.checkout", "outcome", "success");
        failure = meters.counter("shop.checkout", "outcome", "failure");
    }
    @GetMapping("/api/products")
    public List<Map<String,Object>> products() {
        return jdbc.queryForList("SELECT id,name,cents FROM products ORDER BY id");
    }
    public record Checkout(int productId, String code) {}
    @PostMapping("/api/checkout")
    public ResponseEntity<?> checkout(@RequestBody Checkout request) {
        try {
            List<Integer> prices = jdbc.queryForList("SELECT cents FROM products WHERE id=?", Integer.class, request.productId());
            if (prices.isEmpty()) return ResponseEntity.badRequest().body(Map.of("error","Unknown product"));
            int percent = discounts.percentage(request.code());
            int total = prices.getFirst() * (100 - percent) / 100;
            jdbc.update("INSERT INTO orders(product_id,total_cents) VALUES (?,?)", request.productId(), total);
            success.increment();
            return ResponseEntity.ok(Map.of("totalCents",total));
        } catch (SQLException | DataAccessException ex) {
            failure.increment();
            failedOrders.incrementAndGet();
            firstFailure.compareAndSet(0, Instant.now().toEpochMilli());
            log.warn("Checkout could not complete: {}", ex.getClass().getSimpleName());
            return ResponseEntity.status(503).body(Map.of("error","Checkout temporarily unavailable"));
        }
    }
    @GetMapping("/api/activity")
    public Map<String,Long> activity() {
        return Map.of("firstFailureMillis", firstFailure.get(), "failedOrders", failedOrders.get(), "successfulOrders", (long) success.count());
    }
    @GetMapping("/api/summary")
    public Map<String,Object> summary() {
        return jdbc.queryForMap("SELECT COUNT(*) AS orders, COALESCE(SUM(total_cents),0) AS revenue_cents FROM orders");
    }
}
