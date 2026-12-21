using Autodesk.Revit.UI;
using Newtonsoft.Json.Linq;
using RevitMCPSDK.API.Base;
using CEM_RevitMCP_CommandSet.Models.Views;
using CEM_RevitMCP_CommandSet.Services.Views;

namespace CEM_RevitMCP_CommandSet.Commands.Views
{
    /// <summary>
    ///     Generic view creation: floor/ceiling plan, section, elevation, 3D, drafting.
    /// </summary>
    public class CreateViewCommand : XExternalEventCommandBase
    {
        private CreateViewEventHandler _handler => (CreateViewEventHandler)Handler;

        public override string CommandName => "create_view";

        public CreateViewCommand(UIApplication uiApp)
            : base(new CreateViewEventHandler(), uiApp) { }

        public override object Execute(JObject parameters, string requestId)
        {
            var data = parameters?.ToObject<ViewCreationRequest>();
            if (data == null || string.IsNullOrWhiteSpace(data.ViewType))
                throw new ArgumentException("viewType is required");

            _handler.Request = data;

            if (RaiseAndWaitForCompletion(20000))
                return _handler.Result;
            throw new TimeoutException("create_view timed out");
        }
    }
}
