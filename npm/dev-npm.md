# dev-npm

Publishes finished npm tarballs, in the order of their dependencies. It is a static program for Linux on x86-64 and ARM64, and needs `tar` with gzip, and npm, or pnpm 12.1 or later.

```sh
npx --yes @convesoft/dev-npm@VERSION publish 1.2.3 dist/npm --dry-run  # shows what it would publish
npx --yes @convesoft/dev-npm@VERSION publish 1.2.3 dist/npm            # publishes every *.tgz in dist/npm
npx --yes @convesoft/dev-npm@VERSION check @me/tool @me/tool-linux-x64 # fails if npm lacks one of them
```

Replace `VERSION` with a fixed version, because the program runs where the right to publish is.

With [`dev`](https://github.com/convesoft/dev), it is the `publish` command of a release:

```toml
[release]
publish = "npx --yes @convesoft/dev-npm@VERSION publish {version} dist/npm"
```

- Every tarball must have the version that you name. All are checked before the first one goes up.
- A package goes up after npm shows those of the others that it depends on. That can take up to 30 minutes for each.
- It is safe to repeat. A package that npm has with the same content is skipped, and other content is an error. So pack once, and publish the same files again.
- A prerelease gets the dist-tag `next`, and any other version `latest`. If that tag is on a higher version, the new one gets `old`.
- Packages are public, and the registry is always `registry.npmjs.org`. Log in as for `npm publish`, with Trusted Publishing or a token. Behind a proxy, set `HTTPS_PROXY`.
- Your `.npmrc` can hold the login and the proxy. It cannot change the registry, the dist-tag or the access.

## Publish with pnpm

npm asks the registry and uploads by default. To let pnpm do both, say so in the `dev.toml` of the repository:

```toml
[extension.npm]
client = "pnpm"
```

This needs pnpm 12.1 or later, and no Node. Nobody has tried Trusted Publishing with it here yet.

npm accepts a Trusted Publisher only for a package that exists. So publish a first version of each package with a login.
