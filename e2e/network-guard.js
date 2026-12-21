import dns from "node:dns";
import dgram from "node:dgram";
import net from "node:net";
import { syncBuiltinESMExports } from "node:module";

const hosts = new Set(["127.0.0.1", "::1", "localhost"]);
const ports = new Set([8000, 5173, 5188]);
const originalConnect = net.Socket.prototype.connect;
const originalLookup = dns.lookup;
const originalPromiseLookup = dns.promises.lookup;

function blocked() {
  throw new Error("Non-test network access is disabled");
}

net.Socket.prototype.connect = function (...args) {
  const first = Array.isArray(args[0]) ? args[0][0] : args[0];
  const options = typeof first === "object" && first !== null ? first : null;
  if (options && options.path != null) blocked();
  const port = options ? options.port : first;
  let host = "localhost";
  if (options) host = options.host ?? host;
  else if (typeof args[1] === "string") host = args[1];
  if (!hosts.has(host) || !ports.has(Number(port))) blocked();
  return Reflect.apply(originalConnect, this, args);
};

dns.lookup = function (host, ...args) {
  if (!hosts.has(host)) blocked();
  return Reflect.apply(originalLookup, dns, [host, ...args]);
};

dns.promises.lookup = function (host, ...args) {
  if (!hosts.has(host)) blocked();
  return Reflect.apply(originalPromiseLookup, dns.promises, [host, ...args]);
};

for (const name of [
  "resolve",
  "resolve4",
  "resolve6",
  "resolveAny",
  "resolveCaa",
  "resolveCname",
  "resolveMx",
  "resolveNaptr",
  "resolveNs",
  "resolvePtr",
  "resolveSoa",
  "resolveSrv",
  "resolveTxt",
  "reverse",
  "lookupService",
]) {
  if (name in dns) dns[name] = blocked;
  if (name in dns.promises) dns.promises[name] = blocked;
  if (name in dns.Resolver.prototype) dns.Resolver.prototype[name] = blocked;
  if (name in dns.promises.Resolver.prototype)
    dns.promises.Resolver.prototype[name] = blocked;
}

dgram.Socket.prototype.send = blocked;
syncBuiltinESMExports();
