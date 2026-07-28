package logic_coder_eval_simple

import std.collection.*

class UnsupportedException <: Exception {
    public init() {
        super("unsupported")
    }
}

public class ScoreFormatter {
    /**
     * Return labels for non-null scores greater than or equal to minScore.
     */
    public static func labelsAtLeast(scores: ArrayList<?Int64>, minScore: Int64): ArrayList<String> {
        throw UnsupportedException()
    }
}

main() {
}
