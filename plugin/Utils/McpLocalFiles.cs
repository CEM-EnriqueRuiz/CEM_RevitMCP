namespace CEM_RevitMCP.Utils
{
    /// <summary>
    /// Where the plugin writes (root decision 0031,
    /// CEM_RevitMCP box: decisions/0026-logs-and-artefacts-in-local-temp.md): its logs go to the local, self-cleaning
    /// <c>%TEMP%\Cemengal\RevitMCP</c> through CEM_CSharpExtended's <c>CemTempFolder</c>, never next to this DLL, which
    /// loads from the ACC menu on colleagues' machines. The socket's token goes to <c>%LOCALAPPDATA%\Cemengal\RevitMCP</c>
    /// (decision 0022, CEM_CSharpExtended's <c>CemLocalToken</c>, in the folder <see cref="Core.RevitServiceLink.App"/> names).
    /// </summary>
    public static class McpLocalFiles
    {
        /// <summary>The app folder under <c>%TEMP%\Cemengal</c>; the command set uses the same one.</summary>
        public const string App = "RevitMCP";
    }
}
