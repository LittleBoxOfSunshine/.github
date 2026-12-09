import argparse
import base64
import json
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_configuration(root=ROOT):
    repositories = json.loads((root / "rulesets/targets.json").read_text())["repositories"]
    if not repositories or len(set(repositories)) != len(repositories):
        raise ValueError("Deployment targets must be nonempty and unique")
    for repository in repositories:
        if not re.fullmatch(r"LittleBoxOfSunshine/[A-Za-z0-9_.-]+", repository):
            raise ValueError(f"Invalid deployment target: {repository}")

    configurations = []
    for path in sorted((root / ".github/rulesets").glob("*.json")):
        config = json.loads(path.read_text())
        if not isinstance(config["name"], str) or not config["name"]:
            raise ValueError(f"{path}: ruleset name must be nonempty")
        if config["target"] != "branch" or config["enforcement"] != "active":
            raise ValueError(f"{path}: expected an active branch ruleset")
        if config["bypass_actors"] != []:
            raise ValueError(f"{path}: this deployment does not permit bypass actors")
        if config["conditions"] != {
            "ref_name": {"include": ["refs/heads/main"], "exclude": []}
        }:
            raise ValueError(f"{path}: expected exact main branch targeting")
        if not config["rules"]:
            raise ValueError(f"{path}: rules must not be empty")
        for rule in config["rules"]:
            if rule["type"] not in {"pull_request", "deletion", "non_fast_forward"}:
                raise ValueError(f"{path}: unsupported rule: {rule['type']}")
            if rule["type"] == "pull_request":
                parameters = rule["parameters"]
                for field in (
                    "dismiss_stale_reviews_on_push",
                    "require_code_owner_review",
                    "require_last_push_approval",
                    "required_review_thread_resolution",
                ):
                    if type(parameters[field]) is not bool:
                        raise ValueError(f"{path}: {field} must be a boolean")
                count = parameters["required_approving_review_count"]
                if type(count) is not int or not 0 <= count <= 10:
                    raise ValueError(f"{path}: approval count must be between 0 and 10")
                methods = parameters["allowed_merge_methods"]
                if not methods or not set(methods) <= {"merge", "squash", "rebase"}:
                    raise ValueError(f"{path}: invalid merge methods")
        configurations.append(config)
    if not configurations or len({c["name"] for c in configurations}) != len(configurations):
        raise ValueError("Ruleset definitions must be nonempty and have unique names")
    return repositories, configurations


def api(endpoint, method="GET", body=None, paginate=False):
    command = ["gh", "api", "--method", method, endpoint]
    if paginate:
        command.extend(["--paginate", "--slurp"])
    if body is not None:
        command.extend(["--input", "-"])
    result = subprocess.run(
        command,
        input=json.dumps(body) if body is not None else None,
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    return json.loads(result.stdout)


def contains_configuration(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and contains_configuration(actual[key], value)
            for key, value in expected.items()
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(actual) == len(expected)
            and all(contains_configuration(a, e) for a, e in zip(actual, expected))
        )
    return type(actual) is type(expected) and actual == expected


def deploy(repository, configurations):
    endpoint = f"repos/{repository}"
    if any(
        rule["type"] == "pull_request" and rule["parameters"]["require_code_owner_review"]
        for config in configurations for rule in config["rules"]
    ):
        ownership = api(f"{endpoint}/contents/.github/CODEOWNERS?ref=main")
        content = base64.b64decode(ownership["content"]).decode()
        entries = [
            line.strip() for line in content.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        owners = entries[0].split()[1:] if len(entries) == 1 else []
        if (
            not owners
            or entries[0].split()[0] != "*"
            or "@LittleBoxOfSunshine" not in owners
            or any(not re.fullmatch(r"@[A-Za-z0-9-]+", owner) for owner in owners)
        ):
            raise ValueError(
                f"{repository}: CODEOWNERS must have one wildcard rule including "
                "'* @LittleBoxOfSunshine'; additional user owners are allowed"
            )
        for owner in owners:
            permission = api(f"{endpoint}/collaborators/{owner[1:]}/permission")
            if permission["permission"] not in {"write", "maintain", "admin"}:
                raise ValueError(f"{repository}: code owner {owner} must have write access")

    pages = api(f"{endpoint}/rulesets?includes_parents=false&per_page=100", paginate=True)
    existing = [ruleset for page in pages for ruleset in page]
    for config in configurations:
        matches = [ruleset for ruleset in existing if ruleset["name"] == config["name"]]
        if len(matches) > 1:
            raise ValueError(f"{repository}: duplicate live ruleset name: {config['name']}")
        if matches:
            ruleset_id = matches[0]["id"]
            api(f"{endpoint}/rulesets/{ruleset_id}", "PUT", config)
        else:
            ruleset_id = api(f"{endpoint}/rulesets", "POST", config)["id"]
        live = api(f"{endpoint}/rulesets/{ruleset_id}")
        if not contains_configuration(live, config):
            raise ValueError(f"{repository}: verification failed for {config['name']}")
        print(f"Verified {repository}: {config['name']} ({ruleset_id})")


def main():
    parser = argparse.ArgumentParser(description="Validate or deploy shared repository rulesets")
    parser.add_argument("--apply", action="store_true", help="Apply configuration through GitHub")
    args = parser.parse_args()
    repositories, configurations = load_configuration()
    print(f"Validated {len(configurations)} rulesets for {', '.join(repositories)}")
    if args.apply:
        for repository in repositories:
            deploy(repository, configurations)


if __name__ == "__main__":
    main()
