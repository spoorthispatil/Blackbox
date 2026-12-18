// Export every function of the imported program as JSON.
//
// Ghidra 12.x post-script (Java). Ghidra 11.3+ dropped Jython, so this is the
// primary exporter; scripts/ghidra_headless.py remains for older installs.
//
// Invoked by backend/ghidra_analyzer.py:
//   analyzeHeadless <project_dir> <project> -import <binary> \
//       -scriptPath scripts -postScript ExportDecompiled.java <output.json> -deleteProject
//
// @category BlackBox
// @runtime Java

import java.io.FileWriter;
import java.io.Writer;
import java.util.ArrayList;
import java.util.List;
import java.util.TreeSet;

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.util.task.ConsoleTaskMonitor;

public class ExportDecompiled extends GhidraScript {

    private static String esc(String s) {
        if (s == null) {
            return "";
        }
        StringBuilder out = new StringBuilder(s.length() + 16);
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"': out.append("\\\""); break;
                case '\\': out.append("\\\\"); break;
                case '\n': out.append("\\n"); break;
                case '\r': out.append("\\r"); break;
                case '\t': out.append("\\t"); break;
                default:
                    if (c < 0x20) {
                        out.append(String.format("\\u%04x", (int) c));
                    } else {
                        out.append(c);
                    }
            }
        }
        return out.toString();
    }

    private static String joinNames(Iterable<Function> functions) {
        if (functions == null) {
            return "";
        }
        TreeSet<String> names = new TreeSet<>();
        for (Function f : functions) {
            names.add(f.getName());
        }
        List<String> quoted = new ArrayList<>();
        for (String name : names) {
            quoted.add("\"" + esc(name) + "\"");
        }
        return String.join(",", quoted);
    }

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 1) {
            printerr("usage: ExportDecompiled.java <output.json>");
            return;
        }
        String outputPath = args[0];

        DecompInterface decompiler = new DecompInterface();
        decompiler.openProgram(currentProgram);
        ConsoleTaskMonitor monitor = new ConsoleTaskMonitor();

        StringBuilder json = new StringBuilder();
        json.append("{\n");
        json.append("  \"program\": \"").append(esc(currentProgram.getName())).append("\",\n");
        json.append("  \"language\": \"").append(esc(currentProgram.getLanguageID().toString())).append("\",\n");
        json.append("  \"image_base\": \"").append(esc(currentProgram.getImageBase().toString())).append("\",\n");
        json.append("  \"ghidra_version\": \"").append(esc(getGhidraVersion())).append("\",\n");
        json.append("  \"engine\": \"ghidra-headless\",\n");
        json.append("  \"functions\": [\n");

        int count = 0;
        FunctionIterator iterator = currentProgram.getFunctionManager().getFunctions(true);
        while (iterator.hasNext()) {
            Function function = iterator.next();
            String code = "";
            DecompileResults results = decompiler.decompileFunction(function, 120, monitor);
            if (results != null && results.decompileCompleted() && results.getDecompiledFunction() != null) {
                code = results.getDecompiledFunction().getC();
            }
            if (count > 0) {
                json.append(",\n");
            }
            json.append("    {\n");
            json.append("      \"name\": \"").append(esc(function.getName())).append("\",\n");
            json.append("      \"address\": \"").append(esc(function.getEntryPoint().toString())).append("\",\n");
            json.append("      \"signature\": \"")
                .append(esc(function.getPrototypeString(false, false))).append("\",\n");
            json.append("      \"decompiled\": \"").append(esc(code)).append("\",\n");
            json.append("      \"callers\": [").append(joinNames(function.getCallingFunctions(monitor))).append("],\n");
            json.append("      \"callees\": [").append(joinNames(function.getCalledFunctions(monitor))).append("],\n");
            json.append("      \"instruction_count\": ").append(function.getBody().getNumAddresses()).append("\n");
            json.append("    }");
            count++;
        }

        json.append("\n  ],\n");
        json.append("  \"function_count\": ").append(count).append("\n");
        json.append("}\n");

        try (Writer writer = new FileWriter(outputPath)) {
            writer.write(json.toString());
        }
        println("exported " + count + " functions to " + outputPath);
    }
}
