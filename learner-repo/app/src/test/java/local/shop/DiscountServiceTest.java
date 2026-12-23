package local.shop;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import javax.sql.DataSource;

class DiscountServiceTest {
    @Test
    void emptyCodeDoesNotRequireDatabase() throws Exception {
        DataSource source = mock(DataSource.class);
        DiscountService service = new DiscountService(source);
        assertEquals(0, service.percentage(null));
        assertEquals(0, service.percentage("  "));
        verifyNoInteractions(source);
    }
}
