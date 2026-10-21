using System.Drawing.Imaging;
using Tesseract;
namespace EdenDeck;
static class ScreenCapture
{
    public static string Layout => string.Join(";",Screen.AllScreens.Select(s=>$"{s.DeviceName}:{s.Bounds}:{s.Primary}"));
    public static async Task<(string Text, byte[] Image)> Read(Region r)
    {
        if(r.Layout!=Layout || r.Width<4 || r.Height<4 || !Screen.AllScreens.Any(s=>s.Bounds.Contains(new Rectangle(r.X,r.Y,r.Width,r.Height)))) throw new InvalidOperationException("A tela mudou. Selecione novamente a região dentro de um monitor.");
        if(r.Width>4096 || r.Height>4096) throw new InvalidOperationException("Selecione uma região menor.");
        using var bmp=new Bitmap(r.Width,r.Height,PixelFormat.Format32bppArgb);
        using(var g=Graphics.FromImage(bmp)) g.CopyFromScreen(r.X,r.Y,0,0,bmp.Size);
        using var memory=new MemoryStream(); bmp.Save(memory,System.Drawing.Imaging.ImageFormat.Png);
        byte[] bytes=memory.ToArray();
        return (await Task.Run(()=>Recognize(bytes)),bytes);
    }
    public static string Recognize(byte[] bytes) {
        TesseractEnviornment.CustomSearchPath=AppContext.BaseDirectory;
        using var engine=new TesseractEngine(Path.Combine(AppContext.BaseDirectory,"tessdata"),"por",EngineMode.LstmOnly);
        using var pix=Pix.LoadFromMemory(bytes);
        using var page=engine.Process(pix,PageSegMode.Auto);
        return page.GetText();
    }

}
sealed class Selector:Form
{
    Point start; Rectangle selection; public Region? Selected;
    public Selector(Screen screen) {
        FormBorderStyle=FormBorderStyle.None; Bounds=screen.Bounds; StartPosition=FormStartPosition.Manual;
        TopMost=true; BackColor=Color.DarkSlateBlue; Opacity=.35; Cursor=Cursors.Cross; DoubleBuffered=true; KeyPreview=true;
        KeyDown+=(_,e)=>{if(e.KeyCode==Keys.Escape) Close();};
        MouseDown+=(_,e)=>{start=e.Location;};
        MouseMove+=(_,e)=>{if(e.Button==MouseButtons.Left){selection=Rectangle.FromLTRB(Math.Min(start.X,e.X),Math.Min(start.Y,e.Y),Math.Max(start.X,e.X),Math.Max(start.Y,e.Y));Invalidate();}};
        MouseUp+=(_,e)=>{if(selection.Width>=4 && selection.Height>=4) Selected=new(Left+selection.X,Top+selection.Y,selection.Width,selection.Height,ScreenCapture.Layout);Close();};
    }
    protected override void OnPaint(PaintEventArgs e){base.OnPaint(e);using var pen=new Pen(Color.White,3);e.Graphics.DrawRectangle(pen,selection);}
}
sealed class Desktop:Form
{
    Settings settings; readonly Label status=new(){AutoSize=true,MaximumSize=new Size(790,0)};
    readonly TextBox text=new(){Multiline=true,ReadOnly=true,Width=790,Height=70};
    readonly ComboBox devices=new(){DropDownStyle=ComboBoxStyle.DropDownList,Width=790};
    readonly ComboBox rules=new(){DropDownStyle=ComboBoxStyle.DropDownList,Width=790};
    readonly ComboBox monitors=new(){DropDownStyle=ComboBoxStyle.DropDownList,Width=790};
    readonly PictureBox preview=new(){Width=790,Height=110,SizeMode=PictureBoxSizeMode.Zoom};
    readonly CheckBox enabledRule=new(){Text="Habilitar reconhecimento deste perfil",AutoSize=true};
    readonly TextBox matchInput=new(){Width=790};
    readonly TextBox aliases=new(){Multiline=true,Width=790,Height=65};
    readonly NumericUpDown interval=new(){Minimum=.5m,Maximum=30,Increment=.5m,DecimalPlaces=1};
    readonly NumericUpDown confirmations=new(){Minimum=1,Maximum=5};
    readonly NumericUpDown threshold=new(){Minimum=.8m,Maximum=1,Increment=.01m,DecimalPlaces=2};
    readonly System.Windows.Forms.Timer timer=new(){Interval=300};
    bool running,busy; int epoch,count; string? candidate,last; Command? pending; string session="";
    Status? bridge;
    public Desktop() {
        Text="Eden Deck · Windows"; Width=860;Height=850;StartPosition=FormStartPosition.CenterScreen;
        string source=Path.Combine(AppContext.BaseDirectory,"payload","settings.json");
        string saved=Path.Combine(Store.Root,"settings.json");
        settings=File.Exists(saved)?(Store.Read<Settings>("settings.json")??throw new InvalidDataException("Configuração ilegível. Arquivo preservado.")):System.Text.Json.JsonSerializer.Deserialize<Settings>(File.ReadAllText(source),Store.Options)!;
        settings.Validate();
        var panel=new FlowLayoutPanel(){Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,AutoScroll=true,Padding=new Padding(18)};Controls.Add(panel);
        void Label(string s)=>panel.Controls.Add(new Label{Text=s,AutoSize=true,Margin=new Padding(0,8,0,4)});
        void Button(string label,Action action) {var b=new Button{Text=label,AutoSize=true};b.Click+=(_,_)=>Safe(action);panel.Controls.Add(b);}
        Label("1. Abra o Stream Deck. Instale a integração e importe Cavum; depois conclua os perfis.");
        Button("Instalar integração / importar Cavum",()=>Integration.Install());
        Button("Concluir perfis (feche o Stream Deck primeiro)",()=>Integration.Complete());
        Label("2. Dispositivo de 15 teclas");panel.Controls.Add(devices);
        devices.SelectedIndexChanged+=(_,_)=>{if(devices.SelectedItem is Device d){Stop();settings.DeviceID=d.Id;Save();}};
        Label("3. Monitor e região do nome do exame · arraste para selecionar; Esc cancela");
        foreach(var screen in Screen.AllScreens) monitors.Items.Add(screen.DeviceName);if(monitors.Items.Count>0)monitors.SelectedIndex=0;panel.Controls.Add(monitors);
        Button("Selecionar região",()=>{Stop();Hide();try{using var select=new Selector(Screen.AllScreens[monitors.SelectedIndex]);select.ShowDialog();if(select.Selected!=null){settings.Region=select.Selected;Save();}}finally{Show();}});
        Button("Testar leitura",()=>{_ = Read(false);});
        Label("Intervalo (s), confirmações consecutivas e limiar");panel.Controls.Add(interval);panel.Controls.Add(confirmations);panel.Controls.Add(threshold);
        interval.Value=(decimal)settings.Interval;confirmations.Value=settings.Confirmations;threshold.Value=(decimal)settings.Threshold;
        foreach(var n in new[]{interval,confirmations,threshold}) n.ValueChanged+=(_,_)=>{Stop();settings.Interval=(double)interval.Value;settings.Confirmations=(int)confirmations.Value;settings.Threshold=(double)threshold.Value;Save();};
        Button("Iniciar",()=>{if(settings.Region==null)throw new InvalidOperationException("Selecione a região.");if(!Ready())throw new InvalidOperationException("Abra Stream Deck e selecione o dispositivo conectado.");Stop();running=true;_ = Loop(epoch);});
        Button("Parar",Stop);panel.Controls.Add(status);panel.Controls.Add(text);panel.Controls.Add(preview);
        Label("Perfil e termos reconhecidos (um por linha)");
        rules.DisplayMember="Name";foreach(var r in settings.Rules)rules.Items.Add(r);panel.Controls.Add(rules);panel.Controls.Add(enabledRule);panel.Controls.Add(aliases);
        rules.SelectedIndexChanged+=(_,_)=>{if(rules.SelectedItem is Rule r){aliases.Text=string.Join(Environment.NewLine,r.Aliases);enabledRule.Checked=r.Enabled;}};rules.SelectedIndex=0;
        Button("Salvar termos",()=>{if(rules.SelectedItem is not Rule r)return;var values=aliases.Lines.Select(s=>s.Trim()).Where(s=>s.Length>0).Distinct().ToArray();if(values.Length==0)throw new InvalidOperationException("Inclua ao menos um termo.");Stop();int i=settings.Rules.FindIndex(x=>x.Id==r.Id);settings.Rules[i]=r with{Aliases=values,Enabled=enabledRule.Checked};rules.Items[rules.SelectedIndex]=settings.Rules[i];Save();});
        Button("Ativar perfil selecionado",()=>{if(rules.SelectedItem is Rule r)Switch(r);});
        Label("Testar termos sem capturar a tela");panel.Controls.Add(matchInput);
        Button("Testar correspondência",()=>{status.Text=Matcher.Match(matchInput.Text,settings.Rules,settings.Threshold)?.Name??"Sem correspondência segura ou leitura ambígua.";});
        FormClosing+=(_,_)=>{Stop();timer.Stop();preview.Image?.Dispose();};timer.Tick+=(_,_)=>Safe(RefreshBridge);timer.Start();status.Text="Leitura parada. Nenhuma captura ou texto OCR é salvo.";
    }
    void Safe(Action a){try{a();}catch(Exception e){Stop();status.Text=e.Message;}}
    void Save()=>Store.Write("settings.json",settings);
    bool Ready()=>bridge is {Connected:true,Fresh:true} && bridge.Devices.Any(d=>d.Id==settings.DeviceID);
    void Stop(){running=false;epoch++;pending=null;candidate=null;count=0;last=null;if(File.Exists(Path.Combine(Store.Root,"command.json")))Store.Write("command.json",new Command(settings.DeviceID,"","cancel"));status.Text="Leitura parada.";}
    void RefreshBridge(){
        bridge=Store.Read<Status>("bridge-status.json");
        var current=(devices.SelectedItem as Device)?.Id;
        var list=bridge is {Connected:true,Fresh:true}?bridge.Devices:[];
        if(string.Join(',',devices.Items.Cast<Device>().Select(d=>d.Id))!=string.Join(',',list.Select(d=>d.Id))){devices.Items.Clear();foreach(var d in list)devices.Items.Add(d);devices.SelectedItem=list.FirstOrDefault(d=>d.Id==settings.DeviceID);if(devices.SelectedIndex<0 && list.Count==1)devices.SelectedIndex=0;}
        if(bridge!=null && bridge.SessionID!=session){session=bridge.SessionID;last=null;candidate=null;count=0;}
        if(running && !Ready()){Stop();status.Text="Conexão perdida. Reconecte e clique em Iniciar.";}
        if(pending!=null){if(bridge?.CommandID==pending.Id){if(bridge.CommandState=="confirmed"){last=pending.Profile;pending=null;status.Text="Perfil confirmado no Stream Deck.";}else if(bridge.CommandState is "error" or "unconfirmed"){Stop();status.Text=bridge.Message;}}if(pending!=null && Store.Now-pending.CreatedAt>10){Stop();status.Text="Troca não confirmada. Confira importação e dispositivo.";}}
    }
    void Switch(Rule r){if(!Ready() || pending!=null)throw new InvalidOperationException("Dispositivo indisponível ou troca pendente.");pending=new(settings.DeviceID,r.Profile);Store.Write("command.json",pending);status.Text="Solicitando "+r.Name;}
    async Task Loop(int generation){while(running && generation==epoch){await Read(true);await Task.Delay(TimeSpan.FromSeconds(settings.Interval));}}
    async Task Read(bool automatic){
        if(busy || settings.Region==null)return;busy=true;int generation=epoch;
        try{var reading=await ScreenCapture.Read(settings.Region);if(generation!=epoch)return;text.Text=reading.Text;using(var memory=new MemoryStream(reading.Image)){using var image=Image.FromStream(memory);var old=preview.Image;preview.Image=new Bitmap(image);old?.Dispose();}var rule=Matcher.Match(reading.Text,settings.Rules,settings.Threshold);status.Text=rule?.Name??"Sem correspondência segura ou leitura ambígua.";
            if(automatic && running){if(candidate==rule?.Profile && rule!=null)count++;else{candidate=rule?.Profile;count=rule==null?0:1;}if(rule!=null && count>=settings.Confirmations && pending==null && last!=rule.Profile)Switch(rule);}
        }catch(Exception e){if(generation==epoch){Stop();status.Text=e.Message;}}finally{busy=false;}
    }
}
