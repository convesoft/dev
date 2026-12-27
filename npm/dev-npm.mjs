#!/usr/bin/env node
// Publishes finished npm tarballs. This runs where the right to publish is, so it is one file and
// needs only Node, npm and curl.
import { spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { parseArgs } from "node:util";
import { gunzipSync } from "node:zlib";

// scripts/pack-npm.sh writes the version here.
const VERSION = "@VERSION@";
const HELP = `Usage:
  dev-npm publish VERSION DIRECTORY [--dry-run]
  dev-npm check NAME...

publish  Publishes every *.tgz in DIRECTORY to registry.npmjs.org. Each must have VERSION. A package
         goes up after npm shows those of the others that it depends on. It is safe to repeat: it
         skips a package that npm already has, and stops if npm has it with other content.
         With --dry-run, it only shows what it would publish.
check    Fails and names the packages that npm does not have.

Options:
  --help     Shows this text
  --version  Shows the version
`;
const REGISTRY = "https://registry.npmjs.org/";
const SECOND = 1000;
// npm can take this long to show a new version.
const LONGEST_WAIT = 30 * 60 * SECOND;

/** An error that the message explains. */
class Failure extends Error {}
class UsageError extends Failure {}

const sleep = (time) => new Promise((done) => setTimeout(done, time));

function run(program, words, options) {
	const ran = spawnSync(program, words, options);
	if (ran.error) throw new Failure(`Cannot run ${program}: ${ran.error.message}`);
	return ran;
}

/**
 * What npm says about a package, or undefined if it does not have it. This does not ask through npm,
 * because each of its files with settings can change the answer. It asks with curl, because Node uses
 * a proxy only since some versions and only when told to. Without `-q`, curl reads a file with settings.
 */
async function ask(name) {
	const words = ["-q", "-sS", "--proto", "=https", "--max-time", "60", "-H", "Cache-Control: no-cache", "-w", "%{http_code}"];
	const options = { encoding: "utf8", maxBuffer: Infinity, stdio: ["ignore", "pipe", "inherit"] };
	for (let attempt = 1; ; attempt++) {
		const ran = run("curl", [...words, REGISTRY + name.replace("/", "%2f")], options);
		// The status follows the answer.
		const status = ran.stdout.slice(-3);
		if (ran.status === 0 && status === "404") return undefined;
		if (ran.status === 0 && status === "200") {
			try {
				return JSON.parse(ran.stdout.slice(0, -3));
			} catch {
				throw new Failure(`Cannot read ${name} on npm: its answer is not JSON.`);
			}
		}
		const canPass = ran.status !== 0 || /^(408|429|5..)$/.test(status);
		if (!canPass || attempt === 4) {
			throw new Failure(`Cannot read ${name} on npm${ran.status === 0 ? `: it answered with ${status}` : ""}.`);
		}
		await sleep(2 ** (attempt - 1) * SECOND);
	}
}

/**
 * Whether npm has this version of `tarball`, and which version has the dist-tag `channel`. Other
 * content under this version is an error, and so is content that cannot be compared.
 */
async function look({ name, version, integrity }, channel) {
	const about = await ask(name);
	if (!about) return { found: false };
	if (!about.versions || !about["dist-tags"]) throw new Failure(`Cannot read ${name} on npm: its answer has no versions.`);
	const known = about.versions[version];
	if (known) {
		const there = known.dist?.integrity?.trim();
		if (!there) throw new Failure(`npm already has ${name}@${version}, but shows no checksum to compare.`);
		if (there !== integrity) {
			throw new Failure(`npm already has ${name}@${version} with other content. Publish the tarballs of that release, or raise the version.`);
		}
	}
	return { found: Boolean(known), current: about["dist-tags"][channel] };
}

/** Whether version `one` is lower than version `other`, by semantic versioning. */
function isLower(one, other) {
	const [a, b] = [one, other].map((version) => {
		const parts = /^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$/.exec(version);
		if (!parts) throw new Failure(`Not a version: ${version}`);
		// A version is higher than its prereleases. A tilde sorts after each word of a prerelease.
		return [...parts.slice(1, 4), ...(parts[4] ?? "~").split(".")];
	});
	const isNumber = (word) => /^\d+$/.test(word);
	let at = 0;
	while (at < a.length && a[at] === b[at]) at++;
	if (at >= a.length || at >= b.length) return a.length < b.length;
	const [x, y] = [a[at], b[at]];
	if (isNumber(x) && isNumber(y)) return BigInt(x) < BigInt(y);
	return isNumber(x) === isNumber(y) ? x < y : isNumber(x);
}

/** The text of package/package.json in the bytes of a tarball. */
function manifestIn(bytes) {
	const tar = gunzipSync(bytes);
	const text = (from, length) => tar.toString("utf8", from, from + length).replace(/\0.*$/s, "");
	const found = [];
	// Each entry is a header of 512 bytes and its content, filled up to a multiple of 512.
	for (let at = 0; at + 512 <= tar.length && tar[at] !== 0; ) {
		const prefix = text(at + 257, 5) === "ustar" ? text(at + 345, 155) : "";
		const name = (prefix && `${prefix}/`) + text(at, 100);
		const digits = text(at + 124, 12).trim();
		if (!/^[0-7]+$/.test(digits)) throw new Error(`the size of ${name} is not readable`);
		const size = parseInt(digits, 8);
		// npm ignores the name of the first folder. So a second such file could be the one that it reads.
		if (/^(\.\/)?[^/]+\/package\.json$/.test(name) && "0\0".includes(String.fromCharCode(tar[at + 156]))) {
			found.push({ name, content: tar.toString("utf8", at + 512, at + 512 + size) });
		}
		at += 512 + Math.ceil(size / 512) * 512;
	}
	if (found.length !== 1 || found[0].name !== "package/package.json") {
		throw new Error("it does not have exactly one package/package.json");
	}
	return found[0].content;
}

/** Reads the tarball `file`: its name, version, checksum, and the names of what it depends on. */
function readTarball(file) {
	const bytes = readFileSync(file);
	let manifest;
	try {
		// npm accepts a byte order mark, and JSON.parse does not.
		manifest = JSON.parse(manifestIn(bytes).replace(/^\uFEFF/, ""));
	} catch (error) {
		throw new Failure(`Cannot read ${file}: ${error.message}`);
	}
	const { name, version } = manifest;
	if (!isName(name)) throw new Failure(`${file} has no valid package name.`);
	if (manifest.private) throw new Failure(`${name} is private, so npm would refuse it.`);
	// Some versions of npm, such as 10.2, prefer these to the options of the command.
	for (const [key, value] of Object.entries(manifest.publishConfig ?? {})) {
		const same = key === "access" ? value === "public" : key.endsWith("registry") ? `${value}`.replace(/\/*$/, "/") === REGISTRY : true;
		if (!same) throw new Failure(`${name} has "${key}": ${JSON.stringify(value)} in the publishConfig of its package.json, which could replace what dev-npm sets. Remove it.`);
	}
	const dependencies = Object.entries({ ...manifest.dependencies, ...manifest.optionalDependencies });
	return {
		file,
		name,
		version,
		integrity: `sha512-${createHash("sha512").update(bytes).digest("base64")}`,
		// npm prefers the field `tag` to the option --tag, and some versions also prefer publishConfig.
		tags: [manifest.tag, manifest.publishConfig?.tag].filter((tag) => tag !== undefined),
		// An alias, such as "npm:other@1.2.3", names the package in its value.
		needs: dependencies.map(([key, wanted]) => /^npm:(@?[^@]+)/i.exec(wanted)?.[1] ?? key),
	};
}

function isName(word) {
	return typeof word === "string" && !/^(node_modules|favicon\.ico)$/i.test(word) && /^(@[a-z0-9_~-][a-z0-9._~-]*\/[a-z0-9_~-]|[a-z0-9~-])[a-z0-9._~-]*$/i.test(word);
}

/** The tarballs in `directory`, each after those that it depends on. `needs` holds only these. */
function readTarballs(directory, version) {
	let files;
	try {
		files = readdirSync(directory).filter((name) => name.endsWith(".tgz")).sort();
	} catch (error) {
		throw new Failure(`Cannot read ${directory}: ${error.message}`);
	}
	if (files.length === 0) throw new Failure(`${directory} has no *.tgz.`);
	const tarballs = new Map();
	for (const file of files) {
		const tarball = readTarball(join(directory, file));
		if (tarball.version !== version) throw new Failure(`${tarball.file} has the version ${tarball.version}, not ${version}.`);
		const same = tarballs.get(tarball.name);
		if (same) throw new Failure(`${same.file} and ${tarball.file} are both ${tarball.name}.`);
		tarballs.set(tarball.name, tarball);
	}

	const ordered = new Set();
	const visit = (tarball, path) => {
		if (ordered.has(tarball)) return;
		const names = [...path, tarball.name];
		if (path.includes(tarball.name)) {
			throw new Failure(`These packages depend on each other: ${names.slice(path.indexOf(tarball.name)).join(" -> ")}`);
		}
		tarball.needs = tarball.needs.filter((name) => tarballs.has(name)).map((name) => tarballs.get(name));
		for (const needed of tarball.needs) visit(needed, names);
		ordered.add(tarball);
	};
	for (const tarball of tarballs.values()) visit(tarball, []);
	return [...ordered];
}

/**
 * The environment without the settings of npm that change what a command does, such as
 * npm_config_dry_run and npm_config_tag. Those that say how to reach npm and log in to it stay.
 */
function environmentForNpm() {
	const kept = /^(\/\/.*|otp|userconfig|globalconfig|cache|ca|cafile|.*proxy)$/s;
	const stays = (name) => {
		// npm ignores the case, and reads `_` as `-`.
		const setting = name.toLowerCase().replaceAll("_", "-");
		return !setting.startsWith("npm-config-") || kept.test(setting.slice("npm-config-".length));
	};
	return Object.fromEntries(Object.entries(process.env).filter(([name]) => stays(name)));
}

function upload({ file, name, version }, tag, dryRun) {
	// An option outranks each file with settings of npm, and `publishConfig` in the package. A registry
	// for the scope outranks the general one, and a scope in a file gives its registry to other packages.
	const options = ["--access=public", `--tag=${tag}`, `--dry-run=${dryRun}`, "--ignore-scripts", "--scope=", `--registry=${REGISTRY}`];
	if (name.startsWith("@")) options.push(`--${name.split("/")[0]}:registry=${REGISTRY}`);
	const ran = run("npm", ["publish", file, ...options], { stdio: "inherit", env: environmentForNpm() });
	if (ran.status !== 0) throw new Failure(`npm did not publish ${name}@${version}.`);
}

async function publish(version, directory, dryRun) {
	const channel = version.includes("-") ? "next" : "latest";
	const tarballs = readTarballs(resolve(directory), version);
	// Every package is checked before the first one is published.
	for (const tarball of tarballs) {
		const { found, current } = await look(tarball, channel);
		tarball.shown = found;
		// A tag never moves to a lower version.
		tarball.tag = !found && current && isLower(version, current) ? "old" : channel;
		const other = tarball.tags.find((tag) => tag !== tarball.tag);
		if (!found && other !== undefined) {
			throw new Failure(`${tarball.name} names the dist-tag ${JSON.stringify(other)} in its package.json, which could replace "${tarball.tag}". Remove it.`);
		}
	}

	// npm can take a while to show a new version.
	const waitFor = async (tarball) => {
		while (!tarball.shown) {
			tarball.shown = (await look(tarball, channel)).found;
			if (tarball.shown) {
				console.log(`published ${tarball.name}@${version} as ${tarball.tag}`);
			} else if (performance.now() - tarball.uploaded >= LONGEST_WAIT) {
				throw new Failure(`npm does not show ${tarball.name}@${version} yet. Run this again later.`);
			} else {
				await sleep(5 * SECOND);
			}
		}
	};
	for (const tarball of tarballs) {
		if (tarball.shown) {
			console.log(`npm already has ${tarball.name}@${version}`);
			continue;
		}
		if (!dryRun) for (const needed of tarball.needs) await waitFor(needed);
		upload(tarball, tarball.tag, dryRun);
		tarball.uploaded = performance.now();
	}
	if (!dryRun) for (const tarball of tarballs) await waitFor(tarball);
}

async function check(names) {
	const missing = [];
	for (const name of names) {
		if (!(await ask(name))) missing.push(name);
	}
	if (missing.length > 0) {
		throw new Failure(`npm does not have ${missing.join(" ")} yet. It accepts a Trusted Publisher only for a package that exists, so publish a first version with a login.`);
	}
}

function readArguments() {
	const boolean = { type: "boolean" };
	try {
		return parseArgs({ allowPositionals: true, options: { "dry-run": boolean, help: boolean, version: boolean } });
	} catch (error) {
		throw new UsageError(error.message);
	}
}

async function main() {
	const { values, positionals } = readArguments();
	const [command, ...words] = positionals;
	if (values.help) return process.stdout.write(HELP);
	if (values.version) return console.log(`dev-npm ${VERSION}`);
	if (command === "publish") {
		if (words.length !== 2) throw new UsageError("publish needs VERSION and DIRECTORY.");
		if (!/^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$/.test(words[0])) throw new UsageError(`Not a version: ${words[0]}`);
		return publish(...words, values["dry-run"] ?? false);
	}
	if (command === "check") {
		if (values["dry-run"]) throw new UsageError("check has no --dry-run.");
		if (words.length === 0) throw new UsageError("check needs the name of a package.");
		const wrong = words.find((word) => !isName(word));
		if (wrong !== undefined) throw new UsageError(`Not the name of a package: ${wrong}`);
		return check(words);
	}
	throw new UsageError(command === undefined ? "A command is missing." : `Not a command: ${command}`);
}

try {
	await main();
} catch (error) {
	console.error(`dev-npm: ${error instanceof Failure ? error.message : error.stack}`);
	if (error instanceof UsageError) console.error("Run `dev-npm --help` to see how to use it.");
	process.exitCode = error instanceof UsageError ? 2 : 1;
}
