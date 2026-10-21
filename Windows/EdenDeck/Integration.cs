using System.Diagnostics;
using System.Text.Json.Nodes;
namespace EdenDeck;
static class Integration
{
    public const string PluginID="com.alebialowas.edendeck";
    public static string Support=>Environment.GetEnvironmentVariable("EDEN_STREAMDECK_DIR")??Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),"Elgato","StreamDeck");
    static string Plugin=>Path.Combine(Support,"Plugins",PluginID+".sdPlugin");
    static string Payload=>Path.Combine(AppContext.BaseDirectory,"payload");
    static void Closed(){if(Process.GetProcessesByName("StreamDeck").Length>0)throw new InvalidOperationException("Encerre o Stream Deck pelo ícone da bandeja e tente novamente. Nenhuma instalação foi iniciada.");}
    static void Copy(string from,string to){Directory.CreateDirectory(to);foreach(var f in Directory.GetFiles(from,"*",SearchOption.AllDirectories)){string dest=Path.Combine(to,Path.GetRelativePath(from,f));Directory.CreateDirectory(Path.GetDirectoryName(dest)!);File.Copy(f,dest);}}
    public static void Install(){
        Closed();string stamp=DateTime.UtcNow.ToString("yyyyMMdd-HHmmss-fffffff");string stage=Plugin+".stage-"+stamp,backup=Path.Combine(Store.Root,"backups",stamp,"plugin");bool moved=false;
        try{Copy(Path.Combine(Payload,PluginID+".sdPlugin"),stage);Closed();if(Directory.Exists(Plugin)){Directory.CreateDirectory(Path.GetDirectoryName(backup)!);Directory.Move(Plugin,backup);moved=true;}Directory.Move(stage,Plugin);}
        catch{if(moved && !Directory.Exists(Plugin))Directory.Move(backup,Plugin);throw;}
        finally{if(Directory.Exists(stage))Directory.Delete(stage,true);}
        MessageBox.Show("Integração instalada. Abra o Stream Deck, aceite a importação de Cavum pelo plugin, depois feche o Stream Deck e clique em Concluir perfis. Backups em "+Path.Combine(Store.Root,"backups"),"Eden Deck");
    }
    public static void Complete(bool notify=true){
        Closed();string destination=Path.Combine(Support,"ProfilesV3");
        var index=JsonNode.Parse(File.ReadAllText(Path.Combine(Payload,"profile-index.json")))!.AsObject();
        var original=JsonNode.Parse(File.ReadAllText(Path.Combine(Payload,"original-profile-index.json")))!.AsObject();
        var installed=new Dictionary<string,JsonObject>();
        foreach(var folder in Directory.GetDirectories(destination,"*.sdProfile")){
            var meta=JsonNode.Parse(File.ReadAllText(Path.Combine(folder,"manifest.json")))!.AsObject();
            if(meta["InstalledByPluginUUID"]?.GetValue<string>()==PluginID){string name=meta["PreconfiguredName"]!.GetValue<string>();if(!installed.TryAdd(name,meta))throw new InvalidDataException("Associação duplicada de perfil. Revise no Stream Deck.");}
        }
        if(installed.Count==0)throw new InvalidOperationException("Abra Stream Deck e importe Cavum pelo perfil fornecido pelo plugin primeiro.");
        var devices=installed.Values.Select(m=>m["Device"]!.ToJsonString()).Distinct().ToArray();
        if(devices.Length!=1)throw new InvalidOperationException("Perfis associados a múltiplos dispositivos. Revise no Stream Deck.");
        var device=JsonNode.Parse(devices[0])!;
        if(device["Model"]?.GetValue<string>()!="20GBA9901")throw new InvalidOperationException("Esta versão requer Stream Deck Mk.2 de 15 teclas, modelo 20GBA9901.");
        string stamp=DateTime.UtcNow.ToString("yyyyMMdd-HHmmss-fffffff"),backup=Path.Combine(Store.Root,"backups",stamp),stage=Path.Combine(Support,".eden-stage-"+stamp);
        var added=new List<string>();
        try{
            Copy(destination,Path.Combine(backup,"ProfilesV3"));
            string prefs=Path.Combine(Support,"ProfilesV3.json");if(File.Exists(prefs))File.Copy(prefs,Path.Combine(backup,"ProfilesV3.json"));
            foreach(var entry in index.Concat(original)){
                string key=entry.Key,folder=entry.Value!.GetValue<string>();
                if(Path.GetFileName(folder)!=folder || !folder.EndsWith(".sdProfile"))throw new InvalidDataException("Caminho de perfil inválido.");
                if(installed.ContainsKey(key))continue;
                string target=Path.Combine(destination,folder);
                if(Directory.Exists(target)){
                    // Original profile is deliberately unassociated; never replace it.
                    if(original.ContainsKey(key))continue;
                    throw new IOException("Perfil já existe sem associação esperada: "+folder);
                }
                string source=Path.Combine(Payload,original.ContainsKey(key)?"OriginalProfiles":"Profiles",folder),staged=Path.Combine(stage,folder);
                Copy(source,staged);string metadata=Path.Combine(staged,"manifest.json");var meta=JsonNode.Parse(File.ReadAllText(metadata))!.AsObject();meta["Device"]=device.DeepClone();
                if(!original.ContainsKey(key)){meta["InstalledByPluginUUID"]=PluginID;meta["PreconfiguredName"]=key;meta["ReadOnly"]=false;}
                File.WriteAllText(metadata,meta.ToJsonString(Store.Options));Closed();Directory.Move(staged,target);added.Add(target);
            }
            Store.Write("profile-installation.json",new {backup,added=added.Select(Path.GetFileName).ToArray()});
        }catch{foreach(var target in added)Directory.Delete(target,true);throw;}
        finally{if(Directory.Exists(stage))Directory.Delete(stage,true);}
        if(notify) MessageBox.Show("Perfis concluídos. Abra Stream Deck e selecione Cavum manualmente. O menu Eden original também está disponível. Teste em um editor sem dados de pacientes antes de usar no aplicativo de laudos.","Eden Deck");
    }
}
