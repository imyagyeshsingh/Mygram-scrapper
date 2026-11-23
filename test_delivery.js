
const fs = require("fs");
const code = fs.readFileSync("views_counter_worker_v2.js", "utf8");
const s = code.indexOf("const PYTHON_CODE = `") + "const PYTHON_CODE = `".length;
const e = code.indexOf("`;\n\n", s);
const py_code = eval("`" + code.substring(s, e) + "`");
console.log("Length of delivered python code:", py_code.length);
fs.writeFileSync("delivered_py.py", py_code);
