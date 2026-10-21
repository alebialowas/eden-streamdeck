using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace EdenDeck;
static class Store
{
    public static string Root => Environment.GetEnvironmentVariable("EDEN_DECK_DATA_DIR") ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "EdenDeck");
    public static readonly JsonSerializerOptions Options = new() { WriteIndented = true, PropertyNamingPolicy = JsonNamingPolicy.CamelCase, PropertyNameCaseInsensitive = true };
    public static double Now => DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() / 1000.0;
    public static T? Read<T>(string file) { try { return JsonSerializer.Deserialize<T>(File.ReadAllText(Path.Combine(Root, file)), Options); } catch (IOException) { return default; } catch (JsonException) { return default; } }
    public static void Write<T>(string file, T value)
    {
        Directory.CreateDirectory(Root);
        string target = Path.Combine(Root, file), temp = target + "." + Guid.NewGuid() + ".tmp";
        try { File.WriteAllText(temp, JsonSerializer.Serialize(value, Options)); File.Move(temp, target, true); }
        finally { if (File.Exists(temp)) File.Delete(temp); }
    }
}
record Rule(string Id, string Name, string Profile, string[] Aliases, bool Enabled = true);
record Region(int X, int Y, int Width, int Height, string Layout);
class Settings
{
    public int Version { get; set; } = 1;
    public double Interval { get; set; } = 1.5;
    public int Confirmations { get; set; } = 2;
    public double Threshold { get; set; } = .86;
    public string DeviceID { get; set; } = "";
    public Region? Region { get; set; }
    public List<Rule> Rules { get; set; } = [];
    public void Validate()
    {
        if (Version != 1 || !double.IsFinite(Interval) || !double.IsFinite(Threshold) || Rules.Count == 0) throw new InvalidDataException("Configuração inválida; arquivo preservado.");
        Interval = Math.Clamp(Interval, .5, 30); Confirmations = Math.Clamp(Confirmations, 1, 5); Threshold = Math.Clamp(Threshold, .8, 1);
    }
}
record Command(string Device, string Profile, string Kind = "switch")
{
    public string Id { get; init; } = Guid.NewGuid().ToString();
    public double CreatedAt { get; init; } = Store.Now;
}
record Device(string Id, string Name, int Type) { public override string ToString() => Name + " · " + Id; }
class Status
{
    public double UpdatedAt { get; set; } = Store.Now;
    public bool Connected { get; set; }
    public List<Device> Devices { get; set; } = [];
    public string CommandID { get; set; } = "";
    public string CommandState { get; set; } = "idle";
    public string Message { get; set; } = "Aguardando Stream Deck.";
    public Dictionary<string,string> ActiveProfiles { get; set; } = [];
    public string SessionID { get; set; } = Guid.NewGuid().ToString();
    public bool Fresh => Store.Now - UpdatedAt is >= -1 and < 5;
}
static class Matcher
{
    public static string Normalize(string value)
    {
        var s = new StringBuilder();
        foreach (char c in value.Normalize(NormalizationForm.FormD)) {
            if (CharUnicodeInfo.GetUnicodeCategory(c) == UnicodeCategory.NonSpacingMark) continue;
            s.Append(char.IsLetterOrDigit(c) ? char.ToLowerInvariant(c) : ' ');
        }
        return string.Join(' ', s.ToString().Split(' ', StringSplitOptions.RemoveEmptyEntries));
    }
    static int Distance(string a, string b)
    {
        int[] prev = Enumerable.Range(0,b.Length+1).ToArray();
        for(int i=0;i<a.Length;i++) { var next=new int[b.Length+1]; next[0]=i+1; for(int j=0;j<b.Length;j++) next[j+1]=Math.Min(Math.Min(next[j]+1,prev[j+1]+1),prev[j]+(a[i]==b[j]?0:1)); prev=next; } return prev[b.Length];
    }
    record Candidate(Rule Rule,double Score,int Tokens,bool Exact,int Start);
    public static Rule? Match(string text, IEnumerable<Rule> rules, double threshold)
    {
        var words=Normalize(text).Split(' ',StringSplitOptions.RemoveEmptyEntries).Take(300).ToArray(); var all=new List<Candidate>();
        foreach(var rule in rules.Where(r=>r.Enabled)) foreach(var alias in rule.Aliases) {
            var tokens=Normalize(alias).Split(' ',StringSplitOptions.RemoveEmptyEntries);
            if(tokens.Length==0) continue;
            for(int start=0;start<=words.Length-tokens.Length;start++) {
                double score=0; bool exact=true,valid=true;
                for(int i=0;i<tokens.Length;i++) { string a=tokens[i],b=words[start+i]; if(a==b) {score++;continue;} exact=false;
                    if(a.Length<5 || b.Length<5 || Math.Abs(a.Length-b.Length)>1 || Distance(a,b)>1) {valid=false;break;}
                    score+=1.0-(double)Distance(a,b)/Math.Max(a.Length,b.Length);
                }
                score/=tokens.Length; if(valid && score>=threshold) all.Add(new(rule,score,tokens.Length,exact,start));
            }
        }
        var ranked=all.OrderByDescending(c=>c.Exact).ThenByDescending(c=>c.Tokens).ThenByDescending(c=>c.Score).ToList();
        if(ranked.Count==0) return null; var best=ranked[0];
        foreach(var other in ranked.Where(c=>c.Rule.Id!=best.Rule.Id)) {
            if(other.Start>=best.Start && other.Start+other.Tokens<=best.Start+best.Tokens && best.Exact && best.Tokens>other.Tokens) continue;
            if(best.Exact && !other.Exact) continue;
            if(best.Score-other.Score<.08) return null;
        } return best.Rule;
    }
}
