/* MCP & CLI page: copy-ready commands that use this page's own address. */
(function() {
  var origin = location.origin, usual = origin === "http://127.0.0.1:8787" || origin === "http://localhost:8787";
  var env = usual ? "" : "OH_URL=" + origin + " ";
  var text = {
    mcGet: "curl -fsSL " + origin + "/oh.py -o oh.py",
    mcCli: [
      "python3 oh.py models --kind video --search kling",
      "python3 oh.py image \"a red panda in a teacup\" --aspect-ratio 1:1",
      "python3 oh.py video \"a red panda surfing\" --duration 5",
      "python3 oh.py history"
    ].map(function(l) { return env + l; }).join("\n"),
    mcClaude: "claude mcp add open-higgsfield" + (usual ? "" : " -e OH_URL=" + origin) + " -- python3 /path/to/oh.py mcp",
    mcCodex: "[mcp_servers.open-higgsfield]\ncommand = \"python3\"\nargs = [\"/path/to/oh.py\", \"mcp\"]" +
      (usual ? "" : "\nenv = { OH_URL = \"" + origin + "\" }"),
    mcCursor: JSON.stringify({ mcpServers: { "open-higgsfield": Object.assign({ command: "python3", args: ["/path/to/oh.py", "mcp"] },
      usual ? {} : { env: { OH_URL: origin } }) } }, null, 2)
  };
  document.addEventListener("DOMContentLoaded", function() {
    Object.keys(text).forEach(function(id) { document.getElementById(id).textContent = text[id]; });
    Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), function(btn) {
      btn.onclick = function() {
        var done = function() {
          btn.textContent = "Copied";
          setTimeout(function() { btn.textContent = "Copy"; }, 1500);
        };
        var value = document.getElementById(btn.getAttribute("data-copy")).textContent;
        if (navigator.clipboard) navigator.clipboard.writeText(value).then(done, function() {});
      };
    });
  });
})();
