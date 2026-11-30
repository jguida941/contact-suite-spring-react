package contactapp.service;

import contactapp.api.exception.DuplicateResourceException;
import contactapp.domain.Task;
import contactapp.domain.TaskStatus;
import contactapp.persistence.store.JpaTaskStore;
import contactapp.persistence.store.TaskStore;
import contactapp.security.Role;
import contactapp.security.User;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.test.util.ReflectionTestUtils;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class TaskServiceMutationTest {

    private static final String PASSWORD_HASH =
            "$2a$10$7EqJtq98hPqEX7fNZaFWoOBiZFn0eTD1yQbFq6Z9erjRzCQXDpG7W";

    @AfterEach
    void resetSingleton() {
        ReflectionTestUtils.setField(TaskService.class, "instance", null);
        SecurityContextHolder.clearContext();
    }

    @Test
    void addTaskThrowsDuplicateWhenStoreReportsExistingId() {
        TaskStore store = mock(TaskStore.class);
        TaskService service = new TaskService(store);
        Task task = new Task("task-dup", "Persist Failure", "Testing duplicate guard");

        when(store.existsById("task-dup")).thenReturn(true);

        assertThatThrownBy(() -> service.addTask(task))
                .isInstanceOf(DuplicateResourceException.class);
    }

    @Test
    void getAllTasksAllUsersThrowsForNonAdmins() {
        // Use legacyStore=false to enable security checks (1-arg constructor sets legacyStore=true)
        final TaskService service = new TaskService(mock(TaskStore.class), false);
        authenticate(Role.USER);

        assertThatThrownBy(service::getAllTasksAllUsers)
                .isInstanceOf(org.springframework.security.access.AccessDeniedException.class)
                .hasMessageContaining("Only ADMIN users");
    }

    @Test
    void getAllTasksAllUsersReturnsCopiesForAdmins() {
        final TaskStore store = mock(TaskStore.class);
        final TaskService service = new TaskService(store);
        authenticate(Role.ADMIN);
        final Task stored = new Task("id-1", "Admin", "Data");
        when(store.findAll()).thenReturn(List.of(stored));

        final List<Task> results = service.getAllTasksAllUsers();

        assertThat(results).hasSize(1);
        assertThat(results.get(0)).isNotSameAs(stored);
    }

    @Test
    void deleteTaskReturnsStoreResult() {
        final TaskStore store = mock(TaskStore.class);
        final TaskService service = new TaskService(store);
        when(store.deleteById("known")).thenReturn(true);

        assertThat(service.deleteTask("known")).isTrue();
        assertThat(service.deleteTask("missing")).isFalse();
    }

    @Test
    void updateTaskReturnsFalseWhenIdMissing() {
        final TaskStore store = mock(TaskStore.class);
        final TaskService service = new TaskService(store);
        when(store.findById("unknown")).thenReturn(Optional.empty());

        assertThat(service.updateTask("unknown", "Name", "Desc")).isFalse();
    }

    @Test
    void updateTaskMutatesExistingRecord() {
        final TaskStore store = mock(TaskStore.class);
        final TaskService service = new TaskService(store);
        final Task existing = new Task("known", "Orig", "Desc");
        when(store.findById("known")).thenReturn(Optional.of(existing));

        final boolean updated = service.updateTask("known", "Updated", "New");

        assertThat(updated).isTrue();
        final ArgumentCaptor<Task> captor = ArgumentCaptor.forClass(Task.class);
        verify(store).save(captor.capture());
        assertThat(captor.getValue().getName()).isEqualTo("Updated");
        assertThat(captor.getValue().getDescription()).isEqualTo("New");
    }

    @Test
    void getTaskByIdReturnsCopyFromStore() {
        final TaskStore store = mock(TaskStore.class);
        final TaskService service = new TaskService(store);
        final Task stored = new Task("copy", "Name", "Desc");
        when(store.findById("copy")).thenReturn(Optional.of(stored));

        assertThat(service.getTaskById("copy"))
                .isPresent()
                .get()
                .isNotSameAs(stored);
    }

    @Test
    void dueDateQueriesDistinguishOverdueFromCompletedAndDueToday() {
        final Clock clock = Clock.fixed(Instant.parse("2030-06-15T12:00:00Z"), ZoneOffset.UTC);
        final LocalDate today = LocalDate.now(clock);
        final JpaTaskStore store = mock(JpaTaskStore.class);
        final TaskService service = TaskService.withClock(store, clock);
        final User user = authenticate(Role.USER);
        final Task late = new Task("late", "Late", "Open", TaskStatus.IN_PROGRESS, today.minusDays(1));
        final Task done = new Task("done", "Done", "Finished", TaskStatus.DONE, today.minusDays(1));
        final Task due = new Task("due", "Due", "Due today", TaskStatus.TODO, today);
        final Task undated = new Task("undated", "Undated", "No deadline");
        when(store.findAll(user)).thenReturn(List.of(late, done, due, undated));

        assertThat(service.getTasksDueBefore(today)).extracting(Task::getTaskId)
                .containsExactlyInAnyOrder("late", "done");
        assertThat(service.getOverdueTasks()).extracting(Task::getTaskId).containsExactly("late");
    }

    @Test
    void projectAndAssigneeQueriesUseTheirOwnFields() {
        final JpaTaskStore store = mock(JpaTaskStore.class);
        final TaskService service = new TaskService(store);
        final User user = authenticate(Role.USER);
        final UUID assignee = UUID.randomUUID();
        final Task assigned = new Task("assigned", "Assigned", "On another project");
        assigned.setProjectId("proj-b");
        assigned.setAssigneeId(assignee);
        final Task open = new Task("open", "Open", "No assignee");
        open.setProjectId("proj-a");
        when(store.findAll(user)).thenReturn(List.of(assigned, open));

        assertThat(service.getTasksByProjectId("proj-a")).extracting(Task::getTaskId).containsExactly("open");
        assertThat(service.getTasksByAssigneeId(assignee)).extracting(Task::getTaskId).containsExactly("assigned");
    }

    private User authenticate(final Role role) {
        final User user = new User(role.name().toLowerCase(), role.name().toLowerCase() + "@example.com", PASSWORD_HASH, role);
        final var token = new UsernamePasswordAuthenticationToken(user, null, user.getAuthorities());
        SecurityContextHolder.getContext().setAuthentication(token);
        return user;
    }
}
