#!/usr/bin/env bash
set -euo pipefail

if (( $# != 2 )); then
    printf '用法：%s 安装包.deb 输出目录\n' "${0##*/}" >&2
    exit 2
fi

directory=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
package=$1
output=$2
name=$(dpkg-deb --field "$package" Package)
version=$(dpkg-deb --field "$package" Version)
arch=$(dpkg-deb --field "$package" Architecture)
dependencies=$(dpkg-deb --field "$package" Depends)
dependency_text='^[a-zA-Z0-9,.+~:() >=-]+$'
if [[ $name != xplore-wifi-assistant || $arch != all || ! $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ || ! $dependencies =~ $dependency_text ]]; then
    printf '%s\n' '请选择由本项目生成的配网助手 Debian 安装包。' >&2
    exit 1
fi

hash=$(sha256sum -- "$package")
hash=${hash%% *}
filename="${name}-install-v${version}.sh"
install -d "$output"
workspace=$(mktemp -d "$output/.installer.XXXXXX")
trap 'rm -r -- "$workspace"' EXIT
while IFS= read -r line; do
    if [[ $line == '@@PAYLOAD@@' ]]; then
        base64 -- "$package"
    else
        line=${line//@@VERSION@@/$version}
        line=${line//@@DEPENDENCIES@@/$dependencies}
        printf '%s\n' "${line//@@SHA256@@/$hash}"
    fi
done < "$directory/install-assistant.sh.in" > "$workspace/$filename"
chmod 755 "$workspace/$filename"
(cd "$workspace" && sha256sum "$filename" > "$filename.sha256")
mv -- "$workspace/$filename" "$workspace/$filename.sha256" "$output/"
printf '%s\n' "$output/$filename"
