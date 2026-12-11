import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const projectDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const configPath = ts.findConfigFile(projectDir, ts.sys.fileExists, "tsconfig.json");
if (!configPath) throw new Error("Could not find frontend tsconfig.json");
const configFile = ts.readConfigFile(configPath, ts.sys.readFile);
if (configFile.error) throw new Error(ts.flattenDiagnosticMessageText(configFile.error.messageText, "\n"));
const config = ts.parseJsonConfigFileContent(configFile.config, ts.sys, projectDir);
const sourceFiles = config.fileNames.filter((file) => path.relative(projectDir, file).replaceAll("\\", "/").startsWith("app/"));
const problems = [];

for (const file of sourceFiles) {
  const sourceText = fs.readFileSync(file, "utf8");
  const source = ts.createSourceFile(file, sourceText, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const relative = path.relative(projectDir, file);
  if (/@ts-ignore\b/.test(sourceText)) problems.push(relative + ": use a typed fix instead of @ts-ignore");

  const visit = (node) => {
    if (node.kind === ts.SyntaxKind.AnyKeyword) {
      const position = source.getLineAndCharacterOfPosition(node.getStart(source));
      problems.push(relative + ":" + (position.line + 1) + ":" + (position.character + 1) + ": avoid explicit any types");
    }
    if (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression)
      && ts.isIdentifier(node.expression.expression) && node.expression.expression.text === "console"
      && ["log", "debug", "info", "warn", "error"].includes(node.expression.name.text)) {
      const position = source.getLineAndCharacterOfPosition(node.getStart(source));
      problems.push(relative + ":" + (position.line + 1) + ":" + (position.character + 1) + ": remove console calls from app code");
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
}

if (problems.length) {
  process.stderr.write(problems.join("\n") + "\n");
  process.exitCode = 1;
} else {
  process.stdout.write("Frontend source lint passed (" + sourceFiles.length + " files; no explicit any, ts-ignore, or console calls).\n");
}
