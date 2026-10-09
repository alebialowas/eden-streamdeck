import Foundation

@main struct MatcherTests {
    static func main() throws {
        let rules = [
            ProfileRule(id: "mao", name: "Mão", profile: "profiles/mao", aliases: ["mão"]),
            ProfileRule(id: "pe", name: "Pé", profile: "profiles/pe", aliases: ["pé"]),
            ProfileRule(id: "calcaneo", name: "Calcâneo", profile: "profiles/calcaneo", aliases: ["calcâneo"]),
            ProfileRule(id: "idade", name: "Idade óssea", profile: "profiles/idade", aliases: ["idade óssea", "mão para idade óssea"]),
            ProfileRule(id: "torax", name: "Tórax", profile: "profiles/torax", aliases: ["tórax"]),
            ProfileRule(id: "lombar", name: "Lombar", profile: "profiles/lombar", aliases: ["coluna lombar", "lombar"]),
            ProfileRule(id: "disabled", name: "Disabled", profile: "profiles/disabled", aliases: ["secreto"], enabled: false)
        ]
        let cases: [(String, String?)] = [
            ("RX MÃO DIREITA", "mao"), ("mao", "mao"), ("pulmão", nil), ("pelve", nil),
            ("RX DO PÉ ESQUERDO", "pe"), ("RX CALCÂNEO DIREITO", "calcaneo"),
            ("calcaueo", "calcaneo"), ("calcaueox", nil), ("", nil), ("   ... ", nil),
            ("MÃO PARA IDADE ÓSSEA", "idade"), ("TÓRAX e COLUNA LOMBAR", nil),
            ("PÉ E MÃO", nil), ("COLUNA LOMBAR", "lombar"), ("secreto", nil),
            ("idade ossea", "idade"), ("Paciente: Exemplo", nil), ("tórax\nPA e perfil", "torax")
        ]
        for (text, expected) in cases {
            let actual = TextMatcher.match(text, rules: rules, threshold: 0.86)
            guard actual.rule?.id == expected else { fatalError("\(text): esperado \(String(describing: expected)); obtido \(actual.reason)") }
        }
        let duplicate = rules + [ProfileRule(id: "duplicate", name: "Duplicado", profile: "other", aliases: ["mão"])]
        assert(TextMatcher.match("mão", rules: duplicate, threshold: 0.86).rule == nil)
        assert(TextMatcher.match("calcaueo", rules: rules, threshold: 1).rule == nil)
        var gate = StabilityGate()
        assert(!gate.observe("mao", required: 2))
        assert(gate.observe("mao", required: 2))
        assert(!gate.observe(nil, required: 2))
        assert(!gate.observe("mao", required: 2))
        assert(!gate.observe("pe", required: 2))
        assert(gate.observe("pe", required: 2))
        gate.reset()
        assert(!gate.observe("pe", required: 2))
        if FileManager.default.fileExists(atPath: ".local/prepared/rules.json") {
            let personal = try JSONDecoder().decode([ProfileRule].self, from: Data(contentsOf: URL(fileURLWithPath: ".local/prepared/rules.json")))
            for rule in personal {
                let result = TextMatcher.match("RX " + rule.name.uppercased(), rules: personal, threshold: 0.86)
                guard result.rule?.id == rule.id else { fatalError("Perfil \(rule.name) não reconhecido: \(result.reason)") }
            }
        }
        print("Matcher: \(cases.count) casos, ambiguidades, limiar e estabilidade aprovados.")
    }
}
