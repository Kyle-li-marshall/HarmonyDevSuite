package demo;

import java.util.HashMap;
import java.util.Map;

public final class TaskView {
    private final Map<String, String> labels = new HashMap<>();

    public void update(String taskId, boolean completed) {
        labels.put(taskId, completed ? "Done" : "Open");
    }

    public String labelFor(String taskId) {
        return labels.get(taskId);
    }
}
