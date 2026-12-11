# Where the Autessa library versions are set

Every example installs the Autessa libraries from PyPI, npm or Maven Central with its normal install command. [`versions.json`](versions.json) is the one place that sets the versions the examples use.

| Language | Registry | Where an example picks the version up |
|---|---|---|
| Python | PyPI | `-r ../../deps/python/<package>.txt` in `requirements.txt`; each file pins the package from `versions.json` |
| TypeScript | npm | the exact version in `package.json`, plus an `overrides` entry so the packages they depend on use the same versions |
| Java | Maven Central | `java/pom.xml`: the parent POM with `<autessa.version>`, which imports `com.autessa:autessa-bom` and manages the `autessa-cdk-maven-plugin`; it is the `<parent>` in each example's `pom.xml` |

## Changing a version

1. Change the version in `versions.json`.
2. Run the script:

   ```bash
   python scripts/use-registry.py --check   # list the files it would change
   python scripts/use-registry.py           # rewrite them
   ```

   It rewrites the Python requirement files, every example's `package.json` and the Java parent POM.
3. In each npm example whose `package.json` changed, refresh the lock file:

   ```bash
   npm install --package-lock-only --ignore-scripts
   ```
