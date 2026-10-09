import Foundation

struct MatchResult {
    let rule: ProfileRule?
    let confidence: Double
    let reason: String
}

enum TextMatcher {
    static func normalize(_ text: String) -> String {
        text.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "pt_BR"))
            .lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted)
            .filter { !$0.isEmpty }.joined(separator: " ")
    }

    static func distance(_ a: String, _ b: String) -> Int {
        let a = Array(a), b = Array(b)
        var previous = Array(0...b.count)
        for (i, ca) in a.enumerated() {
            var current = [i + 1] + Array(repeating: 0, count: b.count)
            for (j, cb) in b.enumerated() {
                current[j + 1] = min(current[j] + 1, previous[j + 1] + 1, previous[j] + (ca == cb ? 0 : 1))
            }
            previous = current
        }
        return previous[b.count]
    }

    private struct Candidate {
        let rule: ProfileRule
        let score: Double
        let tokens: Int
        let exact: Bool
        let start: Int
    }

    static func match(_ text: String, rules: [ProfileRule], threshold: Double) -> MatchResult {
        // Bound work even when a mistakenly large capture includes an entire report.
        let words = Array(normalize(text).split(separator: " ").prefix(300)).map(String.init)
        guard !words.isEmpty else { return MatchResult(rule: nil, confidence: 0, reason: "Nenhum texto legível.") }
        var candidates: [Candidate] = []
        for rule in rules where rule.enabled {
            for alias in rule.aliases {
                let tokens = normalize(alias).split(separator: " ").map(String.init)
                guard !tokens.isEmpty, tokens.count <= words.count else { continue }
                for start in 0...(words.count - tokens.count) {
                    var total = 0.0
                    var exact = true
                    var valid = true
                    for (i, token) in tokens.enumerated() {
                        let word = words[start + i]
                        if word == token { total += 1; continue }
                        exact = false
                        // Short words require exact token boundaries: pé ≠ pelve, mão ≠ pulmão.
                        guard token.count >= 5, word.count >= 5, abs(token.count - word.count) <= 1 else { valid = false; break }
                        let edits = distance(token, word)
                        guard edits <= 1 else { valid = false; break }
                        total += 1 - Double(edits) / Double(max(token.count, word.count))
                    }
                    if valid {
                        let score = total / Double(tokens.count)
                        if score >= threshold { candidates.append(Candidate(rule: rule, score: score, tokens: tokens.count, exact: exact, start: start)) }
                    }
                }
            }
        }
        // A specific phrase wins over a contained generic token ("idade óssea mão" vs "mão").
        let ranked = candidates.sorted {
            if $0.exact != $1.exact { return $0.exact }
            if $0.tokens != $1.tokens { return $0.tokens > $1.tokens }
            return $0.score > $1.score
        }
        guard let best = ranked.first else { return MatchResult(rule: nil, confidence: 0, reason: "Sem correspondência confiável. Ajuste os termos ou a área.") }
        for other in ranked where other.rule.id != best.rule.id {
            let contained = other.start >= best.start && other.start + other.tokens <= best.start + best.tokens
            if contained && best.exact && best.tokens > other.tokens { continue }
            if best.exact && !other.exact { continue }
            if best.score - other.score < 0.08 {
                return MatchResult(rule: nil, confidence: best.score, reason: "Leitura ambígua: \(best.rule.name) / \(other.rule.name). Restrinja a área ao nome do exame.")
            }
        }
        return MatchResult(rule: best.rule, confidence: best.score, reason: "\(best.rule.name) · \(Int(best.score * 100))%")
    }
}

struct StabilityGate {
    private(set) var candidate: String?
    private(set) var count = 0
    mutating func reset() { candidate = nil; count = 0 }
    mutating func observe(_ id: String?, required: Int) -> Bool {
        guard let id else { reset(); return false }
        if candidate == id { count += 1 } else { candidate = id; count = 1 }
        return count >= max(1, required)
    }
}
