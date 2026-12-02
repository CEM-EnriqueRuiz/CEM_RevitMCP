using System;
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
    /// machine) and the service link (<see cref="ServiceLink"/>, the NES service, CEMENGAL/CEM_Workspace#21). Each request is
    /// the same JSON-RPC 2.0 message, parsed and validated here, let through by the endpoint's own
    /// <see cref="Authorize"/>, and only then dispatched through the one <see cref="CommandExecutor"/> (the audited
    /// chokepoint), so a tool behaves the same whichever way it came. Revit's closing stops the endpoint whatever the
    /// host does (decision 0022).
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
        /// Null to run the request, else the JSON-RPC error response to send instead. Called before
        /// <see cref="CommandExecutor"/>; it may remove params that must not reach a command or a log.
        /// </summary>
        protected abstract string Authorize(JsonRPCRequest request);

        protected string ProcessJsonRPCRequest(string requestJson)
        {
            JsonRPCRequest request;

            try
            {
                // 解析JSON-RPC请求
                // Parse JSON-RPC requests.
                request = JsonConvert.DeserializeObject<JsonRPCRequest>(requestJson);

                // 验证请求格式是否有效
                // Verify that the request format is valid.
                if (request == null || !request.IsValid())
                {
                    return CreateErrorResponse(
                        null,
                        JsonRPCErrorCodes.InvalidRequest,
                        "Invalid JSON-RPC request"
                    );
                }

                string refused = Authorize(request);
                if (refused != null) return refused;

                // CEM divergence: dispatch through CommandExecutor (the single chokepoint) so every
                // call, including send_code_to_revit, reaches the ActionLogger audit log. Upstream
                // executed the command directly here, which bypassed the log.
                return _commandExecutor.ExecuteCommand(request);
            }
            catch (JsonException)
            {
                // JSON解析错误
                // JSON parsing error.
                return CreateErrorResponse(
                    null,
                    JsonRPCErrorCodes.ParseError,
                    "Invalid JSON"
                );
            }
            catch (Exception ex)
            {
                // 处理请求时的其他错误
                // Catch other errors produced when processing requests.
                return CreateErrorResponse(
                    null,
                    JsonRPCErrorCodes.InternalError,
                    $"Internal error: {ex.Message}"
                );
            }
        }

        // CEM (decision 0022): the host may never call the plugin's OnShutdown (CEM_RibbonUI has none), which left the
        // token file behind after Revit closed. Revit's own closing event stops the endpoint whatever the host does;
        // the OnShutdown path then finds it stopped. One subscription at a time, removed on Stop.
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
