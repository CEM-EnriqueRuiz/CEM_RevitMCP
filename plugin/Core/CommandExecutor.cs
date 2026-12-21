using Newtonsoft.Json.Linq;
using CEM_RevitMCP.Utils;
using RevitMCPSDK.API.Interfaces;
using RevitMCPSDK.API.Models.JsonRPC;
using RevitMCPSDK.Exceptions;
using System;
using System.Threading;

namespace CEM_RevitMCP.Core
{
    public class CommandExecutor
    {
        private readonly ICommandRegistry _commandRegistry;
        private readonly ILogger _logger;

        public CommandExecutor(ICommandRegistry commandRegistry, ILogger logger)
        {
            _commandRegistry = commandRegistry;
            _logger = logger;
        }

        /// <summary>
        /// The thread's data slot a command reads its call's closing from: the command set's
        /// <c>ExternalEventTurn.ClosingSlot</c>, which this add-in cannot reference (it loads the set by reflection).
        /// </summary>
        public const string CallClosingSlot = "CEM_RevitMCP.CallClosing";

        /// <summary>
        /// Runs <paramref name="work"/> with <paramref name="closing"/> in this thread's <see cref="CallClosingSlot"/>,
        /// and puts back what was there (CEMENGAL/CEM_Workspace#76): a command waiting for Revit gives up, and its write
        /// never runs, when the connection that brought its call closes before Revit starts it.
        /// </summary>
        public static T WithClosing<T>(CancellationToken closing, Func<T> work)
        {
            LocalDataStoreSlot slot = Thread.GetNamedDataSlot(CallClosingSlot);
            object before = Thread.GetData(slot);
            Thread.SetData(slot, closing);
            try
            {
                return work();
            }
            finally
            {
                Thread.SetData(slot, before);
            }
        }

        /// <summary>
        /// Executes a Revit command declared inside a JSON-RPC request.
        /// </summary>
        /// <param name="request">A JSON-RPC request.</param>
        /// <param name="closing">Cancelled when the connection that brought it closes (<see cref="WithClosing"/>).</param>
        /// <returns></returns>
        public string ExecuteCommand(JsonRPCRequest request, CancellationToken closing = default)
        {
            try
            {
                // 查找命令
                // Find command
                if (!_commandRegistry.TryGetCommand(request.Method, out var command))
                {
                    _logger.Warning("未找到命令: {0}\nCommand not found: {0}", request.Method);
                    return CreateErrorResponse(request.Id,
                        JsonRPCErrorCodes.MethodNotFound,
                        $"未找到方法: '{request.Method}'\nMethod not found: '{request.Method}'");
                }

                _logger.Info("执行命令: {0}", request.Method);

                // 取一次输入参数，既用于执行也用于审计日志。
                // Capture params once — used both for execution and for the audit log.
                JObject paramsObject = request.GetParamsObject();

                // 执行命令
                // Execute command
                try
                {
                    object result = WithClosing(closing, () => command.Execute(paramsObject, request.Id));
                    _logger.Info("命令 {0} 执行成功\nCommand {0} executed successfully.", request.Method);

                    ActionLogger.Log(request.Method, paramsObject, true, DescribeResult(result));
                    return CreateSuccessResponse(request.Id, result);
                }
                catch (CommandExecutionException ex)
                {
                    _logger.Error("命令 {0} 执行失败: {1}\nCommand {0} failed to execute: {1}", request.Method, ex.Message);
                    ActionLogger.Log(request.Method, paramsObject, false, ex.Message);
                    return CreateErrorResponse(request.Id,
                        ex.ErrorCode,
                        ex.Message,
                        ex.ErrorData);
                }
                catch (Exception ex)
                {
                    _logger.Error("命令 {0} 执行时发生异常: {1}\nAn exception occurred while executing command {0}: {1}", request.Method, ex.Message);
                    ActionLogger.Log(request.Method, paramsObject, false, ex.Message);
                    return CreateErrorResponse(request.Id,
                        JsonRPCErrorCodes.InternalError,
                        ex.Message);
                }
            }
            catch (Exception ex)
            {
                _logger.Error("执行命令处理过程中发生异常: {0}\nAn exception has occurred durion command execution: {0}", ex.Message);
                return CreateErrorResponse(request.Id,
                    JsonRPCErrorCodes.InternalError,
                    $"内部错误: {ex.Message}\nInternal error: {ex.Message}");
            }
        }

        /// <summary>
        /// 为审计日志提炼一条结果信息：优先取AIResult风格的Message字段，
        /// 否则退回到紧凑JSON。截图等大base64负载不展开。
        /// Distill a result message for the audit log: prefer an AIResult-style Message,
        /// otherwise a compact JSON. Avoid dumping large base64 payloads (e.g. screenshots).
        /// </summary>
        private static string DescribeResult(object result)
        {
            try
            {
                if (result == null)
                    return "(null)";

                JToken token = result is JToken jt ? jt : JToken.FromObject(result);

                if (token is JObject obj)
                {
                    // 不记录大体积字段（截图base64等）。Don't log bulky fields.
                    foreach (var key in new[] { "imageBase64", "ImageBase64" })
                        if (obj[key] != null) obj[key] = "<base64 omitted>";

                    var msg = obj["message"] ?? obj["Message"];
                    if (msg != null && msg.Type == JTokenType.String)
                        return msg.Value<string>();

                    return obj.ToString(Newtonsoft.Json.Formatting.None);
                }

                return token.ToString(Newtonsoft.Json.Formatting.None);
            }
            catch
            {
                return "(unserializable result)";
            }
        }

        private string CreateSuccessResponse(string id, object result)
        {
            var response = new JsonRPCSuccessResponse
            {
                Id = id,
                Result = result is JToken jToken ? jToken : JToken.FromObject(result)
            };

            return response.ToJson();
        }

        private string CreateErrorResponse(string id, int code, string message, object data = null)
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
