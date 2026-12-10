# Where the examples get the Autessa libraries

> Private preview. The Autessa libraries are not on PyPI, npm or Maven Central yet.

Until they are, every example gets them from this folder. That way there is one place to change later.

| Language | Preview source | Used by examples as |
|---|---|---|
| Python | `python/*.txt`: git URLs pinned to a commit | `-r ../../deps/python/<package>.txt` in `requirements.txt` |
| TypeScript | `js/*.tgz`: packed builds of each package | `"file:../../deps/js/<package>-<version>.tgz"` in `package.json`, plus an `overrides` entry so the packages they depend on resolve to these files too |
| Java | `java/pom.xml`: the parent POM with `<autessa.version>`, which imports `com.autessa:autessa-bom` and manages the `autessa-cdk-maven-plugin` | `<parent>` in each example's `pom.xml`. Install the libraries into your local Maven repository first: clone `autessa-java` and run `./mvnw install -DskipTests`. |

The git URLs point at private repositories during the preview, so you need read access to them.

## Switching to registry versions

When the libraries are published:

1. Put the published versions in `versions.json`.
2. Run the switch script:

   ```bash
   python scripts/use-registry.py --check   # list the files it would change
   python scripts/use-registry.py           # rewrite them
   ```

   The script rewrites the Python requirement files, every example's `package.json` and the Java parent POM.
3. Delete `deps/js/` and the TypeScript examples' `package-lock.json` files, then reinstall.
