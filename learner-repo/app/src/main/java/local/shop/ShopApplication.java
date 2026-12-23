package local.shop;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
@SpringBootApplication
public class ShopApplication {
    public static void main(String[] args) { SpringApplication.run(ShopApplication.class, args); }
    @org.springframework.context.event.EventListener(org.springframework.boot.context.event.ApplicationReadyEvent.class)
    public void checkCatalogThumbnails() {
        if (!java.nio.file.Files.isDirectory(java.nio.file.Path.of("/app/catalog-thumbnails"))) {
            org.slf4j.LoggerFactory.getLogger(ShopApplication.class).warn("Catalog thumbnail directory unavailable; text catalog remains available");
        }
    }
}
