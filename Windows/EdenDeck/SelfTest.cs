using System.Text.Json.Nodes;
namespace EdenDeck;
static class SelfTest
{
    public static int Run(){
        string root=Path.Combine(Path.GetTempPath(),"eden-test-"+Guid.NewGuid());Environment.SetEnvironmentVariable("EDEN_DECK_DATA_DIR",root);
        int count=0;void Check(bool ok,string label){if(!ok)throw new Exception(label);count++;}
        try{
            Rule hand=new("hand","Mão","profiles/mao",["mão"]),foot=new("foot","Pé","profiles/pe",["pé"]),bone=new("bone","Idade óssea","profiles/ossea",["idade óssea mão"]),lung=new("lung","Pulmão","profiles/pulmao",["pulmão"]);
            Rule[] rules=[hand,foot,bone,lung];
            Check(Matcher.Normalize("MÃO / Pé")=="mao pe","diacritics");
            Check(Matcher.Match("pulmão",rules,.86)==lung,"word boundary");
            Check(Matcher.Match("pelve",rules,.86)==null,"short aliases");
            Check(Matcher.Match("idade óssea mão",rules,.86)==bone,"specific phrase");
            Check(Matcher.Match("mão e pé",rules,.86)==null,"ambiguity");
            Check(Matcher.Match("pulmao",rules,.86)==lung,"normalization");
            Check(Matcher.Match("pulmãp",rules,.8)==lung,"one OCR edit");
            using(var bmp=new System.Drawing.Bitmap(950,130)) {
                using(var graphics=System.Drawing.Graphics.FromImage(bmp)) { graphics.Clear(System.Drawing.Color.White);using var font=new System.Drawing.Font("Arial",42);graphics.DrawString("EXAME ABDOME",font,System.Drawing.Brushes.Black,10,25); }
                using var image=new MemoryStream();bmp.Save(image,System.Drawing.Imaging.ImageFormat.Png);
                Check(Matcher.Normalize(ScreenCapture.Recognize(image.ToArray())).Contains("abdome"),"offline Portuguese OCR synthetic bitmap");
            }
            Store.Write("command.json",new Command("deck","profiles/mao"));var old=Store.Read<Command>("command.json")!;
            var sent=new List<string>();double clock=Store.Now;
            var bridge=new Bridge("test",JsonNode.Parse("{\"Profiles\":[{\"Name\":\"profiles/mao\"}]}")!,o=>{sent.Add(System.Text.Json.JsonSerializer.Serialize(o));return Task.CompletedTask;},()=>clock);
            bridge.Handle(JsonNode.Parse("{\"event\":\"deviceDidConnect\",\"device\":\"deck\",\"deviceInfo\":{\"type\":0,\"name\":\"test\"}}")!);
            bridge.Poll().GetAwaiter().GetResult();Check(Store.Read<Status>("bridge-status.json")!.CommandState=="idle","startup does not replay");
            Store.Write("command.json",new Command("deck","profiles/other"));bridge.Poll().GetAwaiter().GetResult();Check(Store.Read<Status>("bridge-status.json")!.CommandState=="error","unknown profile");
            Store.Write("command.json",new Command("deck","profiles/mao"){CreatedAt=Store.Now-6});bridge.Poll().GetAwaiter().GetResult();Check(Store.Read<Status>("bridge-status.json")!.CommandState=="error","expired command");
            Store.Write("command.json",new Command("deck","","cancel"));bridge.Poll().GetAwaiter().GetResult();Check(Store.Read<Status>("bridge-status.json")!.CommandState=="cancelled","cancel");
            Store.Write("command.json",new Command("deck","profiles/mao"){CreatedAt=clock});bridge.Poll().GetAwaiter().GetResult();Check(Store.Read<Status>("bridge-status.json")!.CommandState=="sent" && sent.Count==1 && sent[0].Contains("switchToProfile"),"switch protocol");
            clock+=9;bridge.Poll().GetAwaiter().GetResult();Check(Store.Read<Status>("bridge-status.json")!.CommandState=="unconfirmed","confirmation timeout");clock=Store.Now;
            bridge.Handle(JsonNode.Parse("{\"event\":\"willAppear\",\"device\":\"deck\",\"action\":\"com.alebialowas.edendeck.control\",\"payload\":{\"settings\":{\"profile\":\"mao\"}}}")!);
            Store.Write("command.json",new Command("deck","profiles/mao"));bridge.Poll().GetAwaiter().GetResult();Check(Store.Read<Status>("bridge-status.json")!.CommandState=="confirmed","visible marker");
            bridge.Handle(JsonNode.Parse("{\"event\":\"willDisappear\",\"device\":\"deck\",\"action\":\"com.alebialowas.edendeck.control\"}")!);
            Store.Write("command.json",new Command("deck","profiles/mao"));bridge.Poll().GetAwaiter().GetResult();Check(Store.Read<Status>("bridge-status.json")!.CommandState=="sent","disappeared marker is not proof");
            bridge.Handle(JsonNode.Parse("{\"event\":\"willAppear\",\"device\":\"deck\",\"action\":\"com.alebialowas.edendeck.control\",\"payload\":{\"settings\":{\"profile\":\"mao\"}}}")!);Check(Store.Read<Status>("bridge-status.json")!.CommandState=="confirmed","pending switch confirmation");
            bridge.Handle(JsonNode.Parse("{\"event\":\"deviceDidDisconnect\",\"device\":\"deck\"}")!);Check(Store.Read<Status>("bridge-status.json")!.Devices.Count==0,"disconnect");
            File.WriteAllText(Path.Combine(root,"command.json"),"{");Check(Store.Read<Command>("command.json")==null,"partial JSON");
            using(var desktop=new Desktop())Check(desktop.Text.Contains("Eden Deck"),"desktop UI construction with bundled settings");
            string support=Path.Combine(root,"synthetic-streamdeck");Environment.SetEnvironmentVariable("EDEN_STREAMDECK_DIR",support);
            string profiles=Path.Combine(support,"ProfilesV3");Directory.CreateDirectory(profiles);
            string payload=Path.Combine(AppContext.BaseDirectory,"payload");
            var index=JsonNode.Parse(File.ReadAllText(Path.Combine(payload,"profile-index.json")))!.AsObject();
            string first=index["profiles/cavum"]!.GetValue<string>();
            string target=Path.Combine(profiles,first);Directory.CreateDirectory(target);
            foreach(var f in Directory.GetFiles(Path.Combine(payload,"Profiles",first),"*",SearchOption.AllDirectories)) {string dest=Path.Combine(target,Path.GetRelativePath(Path.Combine(payload,"Profiles",first),f));Directory.CreateDirectory(Path.GetDirectoryName(dest)!);File.Copy(f,dest);}
            string metadata=Path.Combine(target,"manifest.json");var native=JsonNode.Parse(File.ReadAllText(metadata))!;
            native["Device"]=JsonNode.Parse("{\"Model\":\"20GBA9901\",\"UUID\":\"synthetic-device\"}");native["InstalledByPluginUUID"]=Integration.PluginID;native["PreconfiguredName"]="profiles/cavum";File.WriteAllText(metadata,native.ToJsonString());
            File.WriteAllText(Path.Combine(target,"keep-edit.txt"),"synthetic edit");
            string unrelated=Path.Combine(profiles,"unrelated.sdProfile");Directory.CreateDirectory(unrelated);File.WriteAllText(Path.Combine(unrelated,"manifest.json"),"{}");
            // A conflicting unassociated destination must roll back all earlier additions.
            var conflict=index.First(e=>e.Key!="profiles/cavum");string collision=Path.Combine(profiles,conflict.Value!.GetValue<string>());Directory.CreateDirectory(collision);File.WriteAllText(Path.Combine(collision,"manifest.json"),"{}");
            bool rejected=false;try{Integration.Complete(false);}catch(IOException){rejected=true;}
            Check(rejected && Directory.GetDirectories(profiles).Length==3,"profile collision rollback");Directory.Delete(collision,true);
            Integration.Complete(false);Check(Directory.GetDirectories(profiles,"*.sdProfile").Length==32,"31 Eden profiles plus unrelated profile");
            Check(File.ReadAllText(Path.Combine(target,"keep-edit.txt"))=="synthetic edit" && File.ReadAllText(Path.Combine(unrelated,"manifest.json"))=="{}","existing edits preserved");
            Integration.Complete(false);Check(Directory.GetDirectories(profiles,"*.sdProfile").Length==32,"idempotent completion");
            Check(Directory.GetDirectories(Path.Combine(root,"backups")).Length>=2,"backups retained");
            File.WriteAllText(Path.Combine(AppContext.BaseDirectory,"self-test-result.txt"),$"PASS: {count} checks; synthetic offline OCR, matcher, bridge events, cancellation, atomic JSON and profile install/rollback. No hardware tested.");return 0;
        }catch(Exception e){File.WriteAllText(Path.Combine(AppContext.BaseDirectory,"self-test-result.txt"),"FAIL: "+e);return 1;}
        finally{if(Directory.Exists(root))Directory.Delete(root,true);}
    }
}
