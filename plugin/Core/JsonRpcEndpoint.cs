using System;
using System.Threading;
using Autodesk.Revit.UI;
using Autodesk.Revit.UI.Events;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using RevitMCPSDK.API.Interfaces;
using RevitMCPSDK.API.Models.JsonRPC;

namespace CEM_RevitMCP.Core
{
    /// <summary>
    /// What the two ways into this Revit share: the local socket (<see cref="SocketService"/>, the Python server on this
    /// machine) and the service link (<see cref="RevitServiceLink"/>, the RevitMCP service, CEMENGAL/CEM_Workspace#21).
    /// Each request was read, checked and let through by CEM_CSharpExtended's <c>CemJsonRpcGate</c>
    /// (CEMENGAL/CEM_Workspace#68: the local socket's asks for its token and runs only the read-only commands; the
    /// link's lets everything through, the service having identified the person), which hands over the envelope it
    /// wrote again from what it read, never the text received. Here it is only dispatched, through the one
    /// <see cref="CommandExecutor"/> (the audited chokepoint), so a tool behaves the same whichever way it came.
    /// Revit's closing stops the endpoint whatever the host does (decision 0022).
    /// </summary>
    public abstract class JsonRpcEndpoint
    {
        protected ILogger _logger;
        protected CommandExecutor _commandExecutor;
        // The UIApplication whose ApplicationClosing calls Stop (decision 0022); null when not subscribed.
        private UIApplication _closingSource;

        /// <summary>Stops the endpoint; idempotent.</summary>
        public abstract void Stop();

        /// <summary>
        /// Runs one request a gate let through and gives its whole JSON-RPC response. A failure here throws: the gate
        /// answers it as an error with the request's id. <paramref name="closing"/> is cancelled when the connection that
        /// brought it closes: what Revit has not started by then never runs (CEMENGAL/CEM_Workspace#76).
        /// </summary>
        protected string Dispatch(string requestJson, CancellationToken closing)
        {
            JsonRPCRequest request = JsonConvert.DeserializeObject<JsonRPCRequest>(requestJson);
            if (request == null || !request.IsValid())
            {
                return CreateErrorResponse(null, JsonRPCErrorCodes.InvalidRequest, "Invalid JSON-RPC request");
            }
            // CEM divergence: dispatch through CommandExecutor (the single chokepoint) so every
            // call, including send_code_to_revit, reaches the ActionLogger audit log. Upstream
            // executed the command directly here, which bypassed the log.
            return _commandExecutor.ExecuteCommand(request, closing);
        }

        // CEM (decision 0022): the host may never call the plugin's OnShutdown (CEM_RibbonUI has none), which left the
        // token file behind after Revit closed. Revit's own closing event stops the endpoint whatever the host does;
        // the OnShutdown path then finds it stopped. One subscription at a time: the socket removes its own on Stop, always
        // on Revit's thread; the service link, which may end on another, keeps it.
        protected void HookShutdown(UIApplication uiApp)
        {
            if (_closingSource != null) return;
            uiApp.ApplicationClosing += OnApplicationClosing;
            _closingSource = uiApp;
        }

        protected void UnhookShutdown()
        {
            var source = _closingSource;
            if (source == null) return;
            _closingSource = null;
            try { source.ApplicationClosing -= OnApplicationClosing; }
            catch (Exception ex)
            {
                // Outside an API context Revit refuses the change; the handler's Stop is a no-op once stopped.
                _logger.Warning("The Revit closing handler could not be removed: {0}", ex.Message);
            }
        }

        private void OnApplicationClosing(object sender, ApplicationClosingEventArgs e) => Stop();

        protected string CreateSuccessResponse(string id, object result)
        {
            var response = new JsonRPCSuccessResponse
            {
                Id = id,
                Result = result is JToken jToken ? jToken : JToken.FromObject(result)
            };

            return response.ToJson();
        }

        protected string CreateErrorResponse(string id, int code, string message, object data = null)
        {
            var response = new JsonRPCErrorResponse
            {
                Id = id,
                Error = new JsonRPCError
                {
                    Code = code,
                    Message = message,
                    Data = data != null ? JToken.FromObject(data) : null
                }
            };

            return response.ToJson();
        }
    }
}
