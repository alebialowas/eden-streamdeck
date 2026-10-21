using System.Diagnostics;
using System.Net.WebSockets;
using System.Text;
using System.Text.Json.Nodes;
namespace EdenDeck;
sealed class Bridge
{
    readonly Status status = new(); readonly Dictionary<string,string> visible = [];
    readonly HashSet<string> allowed; readonly ClientWebSocket socket = new();
    readonly string context; string handled; Command? pending;
    readonly SemaphoreSlim gate=new(1,1); readonly Func<object,Task>? testSender; readonly Func<double> now;
    public Bridge(string context, JsonNode manifest, Func<object,Task>? testSender=null, Func<double>? clock=null) {
        this.testSender=testSender;now=clock??(()=>Store.Now);
        this.context=context; allowed=manifest["Profiles"]!.AsArray().Select(p=>p!["Name"]!.GetValue<string>()).ToHashSet();
        handled=Store.Read<Command>("command.json")?.Id ?? "";
    }
    void Persist() { status.UpdatedAt=Store.Now; Store.Write("bridge-status.json",status); }
    async Task Send(object value) { if(testSender!=null){await testSender(value);return;} var bytes=Encoding.UTF8.GetBytes(System.Text.Json.JsonSerializer.Serialize(value)); await socket.SendAsync(new ArraySegment<byte>(bytes),WebSocketMessageType.Text,true,CancellationToken.None); }
    public static async Task<int> Run(string[] args) {
        string Arg(string key) { int i=Array.IndexOf(args,key); return i>=0 && i+1<args.Length ? args[i+1] : throw new ArgumentException(key); }
        try {
            int port=int.Parse(Arg("-port")); if(port<1 || port>65535) return 2;
            var manifest=JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory,"manifest.json")))!;
            var bridge=new Bridge(Arg("-pluginUUID"),manifest);
            var info=JsonNode.Parse(Arg("-info"))!;
            foreach(var d in info["devices"]?.AsArray() ?? new JsonArray()) if(d!["type"]!.GetValue<int>()==0) bridge.status.Devices.Add(new(d["id"]!.GetValue<string>(),d["name"]?.GetValue<string>()??"Stream Deck",0));
            await bridge.socket.ConnectAsync(new Uri($"ws://127.0.0.1:{port}"),CancellationToken.None);
            await bridge.Send(new { @event=Arg("-registerEvent"), uuid=bridge.context });
            bridge.status.Connected=true; bridge.Persist();
            var receive=bridge.Receive();
            while(!receive.IsCompleted) { await bridge.Poll(); await Task.Delay(300); }
            await receive; bridge.status.Connected=false;bridge.status.Message="Conexão Stream Deck encerrada.";bridge.Persist();return 0;
        } catch { Store.Write("bridge-status.json",new Status { CommandState="error",Message="Bridge desconectada. Reinicie o Stream Deck." }); return 1; }
    }
    public async Task Poll() { await gate.WaitAsync(); try { await PollCore(); } finally {gate.Release();} }
    async Task PollCore() {
        var command=Store.Read<Command>("command.json");
        if(command?.Kind=="cancel" && command.Id!=handled) { handled=command.Id; pending=null; status.CommandID=command.Id; status.CommandState="cancelled"; }
        if(pending!=null && now()-pending.CreatedAt>8) { pending=null; status.CommandState="unconfirmed"; status.Message="O Stream Deck não confirmou o perfil. Confira a importação."; }
        if(pending==null && command!=null && command.Id!=handled) {
            handled=command.Id; status.CommandID=command.Id;
            if(command.Kind!="switch" || now()-command.CreatedAt is < -1 or >=5 || !allowed.Contains(command.Profile) || !status.Devices.Any(d=>d.Id==command.Device)) { status.CommandState="error"; status.Message="Comando expirado, perfil ou dispositivo inválido."; }
            else if(visible.GetValueOrDefault(command.Device)==command.Profile) status.CommandState="confirmed";
            else { pending=command; status.CommandState="sent"; await Send(new { @event="switchToProfile",context,device=command.Device,payload=new { profile=command.Profile,page=0 } }); }
        } Persist();
    }
    async Task Receive() {
        byte[] buffer=new byte[8192];
        while(socket.State==WebSocketState.Open) {
            using var stream=new MemoryStream(); WebSocketReceiveResult part;
            do { part=await socket.ReceiveAsync(new ArraySegment<byte>(buffer),CancellationToken.None); if(part.MessageType==WebSocketMessageType.Close) return; stream.Write(buffer,0,part.Count); if(stream.Length>1048576) throw new InvalidDataException(); } while(!part.EndOfMessage);
            await gate.WaitAsync();try {Handle(JsonNode.Parse(stream.ToArray())!);}finally{gate.Release();}
        }
    }
    public void Handle(JsonNode o) {
        string device=o["device"]?.GetValue<string>()??"", ev=o["event"]?.GetValue<string>()??"";
        if(ev is "deviceDidConnect" or "deviceDidChange") { status.Devices.RemoveAll(d=>d.Id==device); if(o["deviceInfo"]?["type"]?.GetValue<int>()==0) status.Devices.Add(new(device,o["deviceInfo"]?["name"]?.GetValue<string>()??"Stream Deck",0)); }
        if(ev=="deviceDidDisconnect") { status.Devices.RemoveAll(d=>d.Id==device); visible.Remove(device); status.ActiveProfiles.Remove(device); }
        if(o["action"]?.GetValue<string>()=="com.alebialowas.edendeck.control") {
            if(ev=="willDisappear") visible.Remove(device);
            if(ev=="willAppear" && o["payload"]?["settings"]?["profile"]?.GetValue<string>() is string key) {
                string profile="profiles/"+key;
                if(allowed.Contains(profile)) { visible[device]=profile; status.ActiveProfiles[device]=profile;
                    if(pending?.Device==device && pending.Profile==profile) {pending=null;status.CommandState="confirmed";status.Message="Perfil confirmado pelo Stream Deck.";}
                }
            }
            if(ev=="keyDown") {
                string app=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","EdenDeck","EdenDeck.exe");
                if(File.Exists(app)) Process.Start(new ProcessStartInfo(app){UseShellExecute=true});
            }
        } Persist();
    }
}
