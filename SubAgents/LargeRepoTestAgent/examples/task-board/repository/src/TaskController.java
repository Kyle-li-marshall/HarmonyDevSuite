package demo;

public final class TaskController {
    private final TaskStore store;
    private final TaskView view;

    public TaskController(TaskStore store, TaskView view) {
        this.store = store;
        this.view = view;
    }

    public void complete(String taskId) {
        store.complete(taskId);
        view.update(taskId, store.isCompleted(taskId));
    }

    public void reopen(String taskId) {
        store.reopen(taskId);
        view.update(taskId, store.isCompleted(taskId));
    }
}
