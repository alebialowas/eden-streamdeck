namespace EdenDeck;
static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        if(args.Contains("-port"))return Bridge.Run(args).GetAwaiter().GetResult();
        if(args.Contains("--self-test"))return SelfTest.Run();
        using var mutex=new Mutex(true,"Local\\EdenDeck.Windows",out bool first);
        if(!first)return 0;
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);Application.EnableVisualStyles();
        try{Application.Run(new Desktop());return 0;}catch(Exception e){MessageBox.Show(e.Message,"Eden Deck");return 1;}
    }
}
