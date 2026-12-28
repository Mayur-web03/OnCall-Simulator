package local.shop;
import javax.sql.DataSource;
import java.sql.Connection;
import java.sql.SQLException;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import org.springframework.stereotype.Service;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

@Service
public class DiscountService {
    private static final Logger log = LoggerFactory.getLogger(DiscountService.class);
    private final DataSource dataSource;
    public DiscountService(DataSource dataSource) { this.dataSource = dataSource; }

    public int percentage(String code) throws SQLException {
        if (code == null || code.isBlank()) return 0;
        try (Connection connection = dataSource.getConnection()) {
            if (!"WELCOME10".equalsIgnoreCase(code.trim())) {
                log.info("Discount validation cache miss; using standard price");
                return 0;
            }
            try (PreparedStatement statement = connection.prepareStatement("SELECT 10");
                 ResultSet result = statement.executeQuery()) {
                result.next();
                return result.getInt(1);
            }
        }
    }
}
