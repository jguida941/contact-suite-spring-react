package contactapp.service;

import contactapp.domain.Appointment;
import contactapp.persistence.entity.AppointmentEntity;
import contactapp.persistence.repository.AppointmentRepository;
import contactapp.security.User;
import contactapp.security.UserRepository;
import contactapp.support.PostgresTestSupport;
import contactapp.support.TestUserFactory;
import java.time.Instant;
import java.util.Date;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.transaction.annotation.Transactional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * Full-stack AppointmentService tests against the disposable PostgreSQL test service.
 */
@SpringBootTest
@ActiveProfiles("integration")
class AppointmentServiceIT extends PostgresTestSupport {

    @Autowired
    private AppointmentService appointmentService;

    @Autowired
    private AppointmentRepository appointmentRepository;
    @Autowired
    private UserRepository userRepository;

    @BeforeEach
    void setUpContext() {
        SecurityContextHolder.clearContext();
    }

    @AfterEach
    void clearContext() {
        SecurityContextHolder.clearContext();
    }

    @Test
    @Transactional
    void addAppointmentPersistsRecord() {
        User owner = authenticateTestUser();
        Appointment appointment = new Appointment(
                "it-appt",
                Date.from(Instant.now().plusSeconds(86_400)),
                "Integration appointment"
        );

        boolean added = appointmentService.addAppointment(appointment);

        assertThat(added).isTrue();
        assertThat(appointmentRepository.findByAppointmentIdAndUser("it-appt", owner)).isPresent();
    }

    @Test
    @Transactional
    void databaseRejectsNullDescription() {
        User owner = userRepository.save(TestUserFactory.createUser("appointment-it-invalid"));
        AppointmentEntity entity = new AppointmentEntity(
                "it-appt-null",
                Instant.now().plusSeconds(86_400),
                null,
                owner
        );

        assertThatThrownBy(() -> appointmentRepository.saveAndFlush(entity))
                .as("description column is NOT NULL")
                .isInstanceOf(DataIntegrityViolationException.class);
    }

    private User authenticateTestUser() {
        User user = userRepository.save(TestUserFactory.createUser());
        var authentication = new UsernamePasswordAuthenticationToken(
                user,
                user.getPassword(),
                user.getAuthorities());
        SecurityContextHolder.getContext().setAuthentication(authentication);
        return user;
    }
}
