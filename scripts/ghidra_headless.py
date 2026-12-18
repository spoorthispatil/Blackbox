# Ghidra post-script: export decompiled functions as JSON.
#
# Usage (from backend/ghidra_analyzer.py, invoked automatically):
#   analyzeHeadless <project_dir> <project_name> -import <binary> \
#       -scriptPath scripts -postScript ghidra_headless.py <output.json> -deleteProject
#
# This script runs inside Ghidra (Jython/PyGhidra Python 2/3 compatible), so it is
# NOT imported by the application. Ghidra-specific classes come from the
# Ghidra environment.
#
# @category BlackBox
# @runtime Jython

import json
import os

from ghidra.app.decompiler import DecompInterface
from ghidra.util.task import ConsoleTaskMonitor


def get_decompiled(function, decompiler, monitor):
    try:
        result = decompiler.decompileFunction(function, 60, monitor)
        if result and result.decompileCompleted():
            return result.getDecompiledFunction().getC()
    except Exception as exc:  # noqa: BLE001 - a single function must not abort the export
        print("decompile failed for %s: %s" % (function.getName(), exc))
    return ""


def list_calls(function):
    names = []
    try:
        for called in function.getCalledFunctions(ConsoleTaskMonitor()):
            names.append(called.getName())
    except Exception:
        pass
    return sorted(set(names))


def main():
    args = getScriptArgs()
    if not args:
        printerr("usage: ghidra_headless.py <output.json>")
        return
    output_path = args[0]
    program = currentProgram
    decompiler = DecompInterface()
    decompiler.openProgram(program)
    monitor = ConsoleTaskMonitor()

    functions = []
    manager = program.getFunctionManager()
    for function in manager.getFunctions(True):
        body = function.getBody()
        functions.append({
            "name": function.getName(),
            "address": str(function.getEntryPoint()),
            "signature": str(function.getPrototypeString(False, False)),
            "decompiled": get_decompiled(function, decompiler, monitor),
            "callers": [f.getName() for f in function.getCallingFunctions(monitor)],
            "callees": list_calls(function),
            "instruction_count": body.getNumAddresses(),
        })

    payload = {
        "program": program.getName(),
        "language": str(program.getLanguageID()),
        "image_base": str(program.getImageBase()),
        "function_count": len(functions),
        "functions": functions,
    }
    with open(output_path, "w") as handle:
        json.dump(payload, handle, indent=2)
    print("exported %d functions to %s" % (len(functions), output_path))


main()
