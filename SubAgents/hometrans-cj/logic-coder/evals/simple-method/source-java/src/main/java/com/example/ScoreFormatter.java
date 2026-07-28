package com.example;

import java.util.ArrayList;
import java.util.List;

public final class ScoreFormatter {
    private ScoreFormatter() {
    }

    // LOGIC_CODER_RANGE_START
    /**
     * Return labels for non-null scores greater than or equal to minScore.
     */
    public static List<String> labelsAtLeast(List<Integer> scores, int minScore) {
        ArrayList<String> labels = new ArrayList<>();
        for (int i = 0; i < scores.size(); i++) {
            Integer score = scores.get(i);
            if (score != null && score >= minScore) {
                labels.add("score-" + score);
            }
        }
        return labels;
    }
    // LOGIC_CODER_RANGE_END
}
