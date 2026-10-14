package demo;

import java.util.HashSet;
import java.util.Set;

public final class TaskStore {
    private final Set<String> completed = new HashSet<>();

    public void complete(String taskId) {
        completed.add(taskId);
    }

    public void reopen(String taskId) {
        completed.remove(taskId);
    }

    public boolean isCompleted(String taskId) {
        return completed.contains(taskId);
    }
}
