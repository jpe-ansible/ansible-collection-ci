# Changelog

## [0.37.5](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.37.4...v0.37.5) (2027-01-02)


### Bug Fixes

* **hatchet_docker:** keep the work loop's plan to the scope of the task ([#281](https://github.com/jpe-ansible/ansible-collection-ci/issues/281)) ([ec1da25](https://github.com/jpe-ansible/ansible-collection-ci/commit/ec1da258a77879313b5985b94c81c54304f2bde2))

## [0.37.4](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.37.3...v0.37.4) (2027-01-02)


### Performance

* **github_runner_arc:** keep OpenTofu providers between jobs ([#278](https://github.com/jpe-ansible/ansible-collection-ci/issues/278)) ([03dbe4c](https://github.com/jpe-ansible/ansible-collection-ci/commit/03dbe4ccd49c386e6254ef14415651e056ce8c06))

## [0.37.3](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.37.2...v0.37.3) (2027-01-02)


### Bug Fixes

* **hatchet_docker:** read the sandbox job id from its field ([#275](https://github.com/jpe-ansible/ansible-collection-ci/issues/275)) ([7b4bef3](https://github.com/jpe-ansible/ansible-collection-ci/commit/7b4bef3c239f9928747043605089ecd87d15edaa))

## [0.37.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.37.1...v0.37.2) (2027-01-02)


### Bug Fixes

* **agent_sandbox:** install the principals file of the loop account ([#272](https://github.com/jpe-ansible/ansible-collection-ci/issues/272)) ([dd6c3cc](https://github.com/jpe-ansible/ansible-collection-ci/commit/dd6c3cc856183cb3db5155d37ed2de7540377b9f))

## [0.37.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.37.0...v0.37.1) (2027-01-02)


### Bug Fixes

* **agent_sandbox:** name the certificate principal of the loop account ([#268](https://github.com/jpe-ansible/ansible-collection-ci/issues/268)) ([0214f20](https://github.com/jpe-ansible/ansible-collection-ci/commit/0214f20a4174a9c9795552cbc11164671d46cabf))
* **hatchet_docker:** read job runs through the server semaphore_write ([#269](https://github.com/jpe-ansible/ansible-collection-ci/issues/269)) ([c2ec5ee](https://github.com/jpe-ansible/ansible-collection-ci/commit/c2ec5eec430b16fa03b41173406769090e82b8db))
* **hatchet_docker:** read job runs through the server the router offers ([c2ec5ee](https://github.com/jpe-ansible/ansible-collection-ci/commit/c2ec5eec430b16fa03b41173406769090e82b8db))

## [0.37.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.36.0...v0.37.0) (2027-01-02)


### Features

* **hatchet_docker:** deliver a validated pull request to a proven change ([#260](https://github.com/jpe-ansible/ansible-collection-ci/issues/260)) ([549ff84](https://github.com/jpe-ansible/ansible-collection-ci/commit/549ff84def173ac44ec0d7934e4b2b4aef84d73f))

## [0.36.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.35.0...v0.36.0) (2027-01-02)


### Features

* **hatchet_docker:** send the tasks of an area to the sandbox coder ([#258](https://github.com/jpe-ansible/ansible-collection-ci/issues/258)) ([9e0f739](https://github.com/jpe-ansible/ansible-collection-ci/commit/9e0f7399087485932b4c8ebf80f3372c50e73c78))


### Bug Fixes

* **github_runner:** leave the stopped token agent alone without replicas ([#263](https://github.com/jpe-ansible/ansible-collection-ci/issues/263)) ([33c16b0](https://github.com/jpe-ansible/ansible-collection-ci/commit/33c16b057138ef765c6b3d2959874bf11a9eff72))

## [0.35.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.34.2...v0.35.0) (2027-01-02)


### Features

* **agent_sandbox:** let the agent-loop account log in with a certificate ([#251](https://github.com/jpe-ansible/ansible-collection-ci/issues/251)) ([9df1fc2](https://github.com/jpe-ansible/ansible-collection-ci/commit/9df1fc278169f3810e29494cc92ab6f9a80f8986))


### Bug Fixes

* read the package index once per hour in install steps ([#259](https://github.com/jpe-ansible/ansible-collection-ci/issues/259)) ([c6ea16a](https://github.com/jpe-ansible/ansible-collection-ci/commit/c6ea16a4119ea369a407f33c0f7a3c1faf137b12))

## [0.34.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.34.1...v0.34.2) (2027-01-02)


### Bug Fixes

* **zot_registry:** serve images in the Docker manifest format ([#252](https://github.com/jpe-ansible/ansible-collection-ci/issues/252)) ([c195c0d](https://github.com/jpe-ansible/ansible-collection-ci/commit/c195c0d4a9bb9314d44d5dd171bb212f055c7534))

## [0.34.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.34.0...v0.34.1) (2027-01-02)


### Bug Fixes

* end async steps as soon as their work is done ([#247](https://github.com/jpe-ansible/ansible-collection-ci/issues/247)) ([22f7288](https://github.com/jpe-ansible/ansible-collection-ci/commit/22f72882ba4818c12904b954d564a3f6b939280a))

## [0.34.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.33.2...v0.34.0) (2027-01-02)


### Features

* **agent_sandbox:** add an account that only starts the local coding tool ([#246](https://github.com/jpe-ansible/ansible-collection-ci/issues/246)) ([e9fdc7a](https://github.com/jpe-ansible/ansible-collection-ci/commit/e9fdc7a03f4c18ae00e9954b2cb1e40217850bc2))


### Bug Fixes

* **hatchet_docker:** name the kind that the task asks for in a refusal ([#248](https://github.com/jpe-ansible/ansible-collection-ci/issues/248)) ([aae21eb](https://github.com/jpe-ansible/ansible-collection-ci/commit/aae21ebb889e73745df35d9362b0e04c7eb196d6))

## [0.33.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.33.1...v0.33.2) (2027-01-02)


### Bug Fixes

* **hatchet_docker:** name the kind of every refused task ([#243](https://github.com/jpe-ansible/ansible-collection-ci/issues/243)) ([3cb165a](https://github.com/jpe-ansible/ansible-collection-ci/commit/3cb165a8d77ecb808004018ca51734a390a5f81c))

## [0.33.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.33.0...v0.33.1) (2027-01-02)


### Bug Fixes

* **hatchet_docker:** merge only what an explicit policy allows ([#240](https://github.com/jpe-ansible/ansible-collection-ci/issues/240)) ([06c96e0](https://github.com/jpe-ansible/ansible-collection-ci/commit/06c96e04de2374760dd7c2c40de7a80a0786635c))

## [0.33.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.32.0...v0.33.0) (2027-01-01)


### Features

* **hatchet_docker:** read a finished diff for changes a person merges ([#236](https://github.com/jpe-ansible/ansible-collection-ci/issues/236)) ([42e37ff](https://github.com/jpe-ansible/ansible-collection-ci/commit/42e37ff075444b60718d78ff0cde2e10022cad87))

## [0.32.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.31.2...v0.32.0) (2027-01-01)


### Features

* **hatchet_docker:** start simple tasks without a person ([#234](https://github.com/jpe-ansible/ansible-collection-ci/issues/234)) ([41b5ffc](https://github.com/jpe-ansible/ansible-collection-ci/commit/41b5ffcdd6ba510af613cf20f2bdec435dcea499))

## [0.31.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.31.1...v0.31.2) (2027-01-01)


### Bug Fixes

* **openhands:** wait for the automation service before its first call ([#231](https://github.com/jpe-ansible/ansible-collection-ci/issues/231)) ([58bb038](https://github.com/jpe-ansible/ansible-collection-ci/commit/58bb038474a64d34177b58da80e9e4fdbea8a2bb))

## [0.31.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.31.0...v0.31.1) (2027-01-01)


### Bug Fixes

* **agent_sandbox:** pull the dispatcher job image at converge ([#228](https://github.com/jpe-ansible/ansible-collection-ci/issues/228)) ([926677e](https://github.com/jpe-ansible/ansible-collection-ci/commit/926677e6591057aee3143348b25ce8a72a83fdee))

## [0.31.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.30.1...v0.31.0) (2026-12-31)


### Features

* **git_mirror:** keep git on the newest packaged version ([#224](https://github.com/jpe-ansible/ansible-collection-ci/issues/224)) ([a5b951b](https://github.com/jpe-ansible/ansible-collection-ci/commit/a5b951b5d77368d2c3bdf6287a49492941eee332))


### Bug Fixes

* **git_mirror:** remove the retired agent ([#225](https://github.com/jpe-ansible/ansible-collection-ci/issues/225)) ([c80c14f](https://github.com/jpe-ansible/ansible-collection-ci/commit/c80c14f6281a0bd52ee51b548eb504eeea5d9ead))

## [0.30.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.30.0...v0.30.1) (2026-12-31)


### Bug Fixes

* **git_mirror:** keep each owner's list of repositories for six hours ([8938477](https://github.com/jpe-ansible/ansible-collection-ci/commit/89384770fa643d1c52e527daacd60944b0ee6a4e))
* **git_mirror:** keep the list of repositories for six hours ([#221](https://github.com/jpe-ansible/ansible-collection-ci/issues/221)) ([8938477](https://github.com/jpe-ansible/ansible-collection-ci/commit/89384770fa643d1c52e527daacd60944b0ee6a4e))

## [0.30.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.29.0...v0.30.0) (2026-12-31)


### Features

* **agent_guest:** manage the admin login of Cribl Edge ([#150](https://github.com/jpe-ansible/ansible-collection-ci/issues/150)) ([03bd8b7](https://github.com/jpe-ansible/ansible-collection-ci/commit/03bd8b7acb7f80773a2841faa094200c7d897ee8))
* **agent_guest:** take over the role from ansible-proxmox-ai ([#23](https://github.com/jpe-ansible/ansible-collection-ci/issues/23)) ([f6c9cf4](https://github.com/jpe-ansible/ansible-collection-ci/commit/f6c9cf432b0ce5106829320be2937919c09c85c6))
* **agent_sandbox:** bring the role level with ansible-proxmox-apps ([#29](https://github.com/jpe-ansible/ansible-collection-ci/issues/29)) ([5efea01](https://github.com/jpe-ansible/ansible-collection-ci/commit/5efea015398700a28a6898189f0bd5015ae540e7))
* **agent_sandbox:** install the host scripts from the pinned job image ([#53](https://github.com/jpe-ansible/ansible-collection-ci/issues/53)) ([0e1f32e](https://github.com/jpe-ansible/ansible-collection-ci/commit/0e1f32eb73831b46ba531856f1cc6ca2852b2b98))
* **agent_sandbox:** run the image with a research job ([#212](https://github.com/jpe-ansible/ansible-collection-ci/issues/212)) ([46249d1](https://github.com/jpe-ansible/ansible-collection-ci/commit/46249d17cb3c71290059d9538cc23323c71cdfc1))
* **agent-sandbox:** return the change of a job without write access as a patch ([#95](https://github.com/jpe-ansible/ansible-collection-ci/issues/95)) ([874bec0](https://github.com/jpe-ansible/ansible-collection-ci/commit/874bec0a9ee44ce36761ddac7baa1ce7700d9818))
* **agent:** qwen-code-local run j-98d2568df074cc6d ([84d60e8](https://github.com/jpe-ansible/ansible-collection-ci/commit/84d60e818a1574944afd5bfe29b48dccaef7752e))
* **agent:** qwen-code-local run j-a1792b3a946a4c5c ([3b2fc33](https://github.com/jpe-ansible/ansible-collection-ci/commit/3b2fc33adf194f515d1d954abefe253b6e7323b2))
* **agent:** qwen-code-local run j-a98bebfb156e65a4 ([eddaf8d](https://github.com/jpe-ansible/ansible-collection-ci/commit/eddaf8d3ee04eb3b9be9e7d2c7888a44cc90bf58))
* **agent:** qwen-code-local run j-b13e6657f6bfd60b ([29b239c](https://github.com/jpe-ansible/ansible-collection-ci/commit/29b239c5b889d4c916d240bf28c607486e449775))
* **agent:** qwen-code-qwencloud run j-393a5908e53dfddc ([67279d0](https://github.com/jpe-ansible/ansible-collection-ci/commit/67279d0f0668eaa5f59fafc86e352bba3c7cdf31))
* describe the arguments of opentofu_cli and openshell ([#66](https://github.com/jpe-ansible/ansible-collection-ci/issues/66)) ([c6367d8](https://github.com/jpe-ansible/ansible-collection-ci/commit/c6367d8ca4acc7520f29dd9586fc83afaeda298b))
* describe the arguments of the package cache roles ([#56](https://github.com/jpe-ansible/ansible-collection-ci/issues/56)) ([29b239c](https://github.com/jpe-ansible/ansible-collection-ci/commit/29b239c5b889d4c916d240bf28c607486e449775))
* **git_mirror:** check a pushed commit before it becomes a pull request ([#92](https://github.com/jpe-ansible/ansible-collection-ci/issues/92)) ([cc6ca10](https://github.com/jpe-ansible/ansible-collection-ci/commit/cc6ca107c932679a492b4ce01a0caf8cec4b6f8f))
* **git_mirror:** mirror only public repositories, without a credential ([#217](https://github.com/jpe-ansible/ansible-collection-ci/issues/217)) ([9667b14](https://github.com/jpe-ansible/ansible-collection-ci/commit/9667b14f99cb77c52f046003a3be686b612e593d))
* **git_mirror:** mirror single public repositories of other owners ([#215](https://github.com/jpe-ansible/ansible-collection-ci/issues/215)) ([0a4483a](https://github.com/jpe-ansible/ansible-collection-ci/commit/0a4483a9ceb07922c9c4f66c0e5f7b077ed5631a))
* **git_mirror:** take every site value from the deployment ([#59](https://github.com/jpe-ansible/ansible-collection-ci/issues/59)) ([cc6f133](https://github.com/jpe-ansible/ansible-collection-ci/commit/cc6f1336fc4201362c7c0887cd315ed0d0cdd4e1))
* **github_runner:** hand the service domain to the jobs ([#169](https://github.com/jpe-ansible/ansible-collection-ci/issues/169)) ([ae7fb0c](https://github.com/jpe-ansible/ansible-collection-ci/commit/ae7fb0c8fd048efc9736324c8f3ec009139239be))
* **github_runner:** level the runner roles with their originals ([#18](https://github.com/jpe-ansible/ansible-collection-ci/issues/18)) ([67279d0](https://github.com/jpe-ansible/ansible-collection-ci/commit/67279d0f0668eaa5f59fafc86e352bba3c7cdf31))
* **github_runner:** neutral defaults and described arguments for both runner roles ([#51](https://github.com/jpe-ansible/ansible-collection-ci/issues/51)) ([9f16bea](https://github.com/jpe-ansible/ansible-collection-ci/commit/9f16bea4c6bb8559a92b662427cb04a4b4e243ae))
* **hatchet_docker:** accept coding tasks whose rollout follows the merge ([#76](https://github.com/jpe-ansible/ansible-collection-ci/issues/76)) ([4c5e0c6](https://github.com/jpe-ansible/ansible-collection-ci/commit/4c5e0c651ddbce733b6ef23cd3ea6ff52d031dae))
* **hatchet_docker:** bring the role level with ansible-proxmox-apps ([#19](https://github.com/jpe-ansible/ansible-collection-ci/issues/19)) ([141ef66](https://github.com/jpe-ansible/ansible-collection-ci/commit/141ef66e6e1d66d5b3fe6b5d1cddb9b27557147e))
* **hatchet_docker:** compute task priority from job size, epic and due date ([#157](https://github.com/jpe-ansible/ansible-collection-ci/issues/157)) ([655d397](https://github.com/jpe-ansible/ansible-collection-ci/commit/655d397b28eda6f6c304d67604e553d87ca911e5))
* **hatchet_docker:** give every development job its own run of 15 minutes ([#112](https://github.com/jpe-ansible/ansible-collection-ci/issues/112)) ([dd5b0f7](https://github.com/jpe-ansible/ansible-collection-ci/commit/dd5b0f7d5b4d9c7937059f8b24bb098c95a33831))
* **hatchet_docker:** list the blocked tasks in the audit ([#80](https://github.com/jpe-ansible/ansible-collection-ci/issues/80)) ([ae79b52](https://github.com/jpe-ansible/ansible-collection-ci/commit/ae79b528f93039358143e869a206e58d9d637c1d))
* **hatchet_docker:** name what a waiting pull request waits for ([#78](https://github.com/jpe-ansible/ansible-collection-ci/issues/78)) ([74d8c02](https://github.com/jpe-ansible/ansible-collection-ci/commit/74d8c02839e5edd9b8f295a821c8cfc8b3b049af))
* **hatchet_docker:** run at most four development job checks at the same time ([#114](https://github.com/jpe-ansible/ansible-collection-ci/issues/114)) ([b0c4a84](https://github.com/jpe-ansible/ansible-collection-ci/commit/b0c4a849551f50c7e30ec5ee57f4fd87fcfabab3))
* **hatchet_docker:** sort the backlog every hour, with a size and possible duplicates ([#41](https://github.com/jpe-ansible/ansible-collection-ci/issues/41)) ([182b281](https://github.com/jpe-ansible/ansible-collection-ci/commit/182b28134a3765e1c3c3c8c40033c16a42219532))
* **hatchet_docker:** start a task only when nothing open blocks it ([#100](https://github.com/jpe-ansible/ansible-collection-ci/issues/100)) ([ad7b907](https://github.com/jpe-ansible/ansible-collection-ci/commit/ad7b90774caf74a8a820da642554dec95e496d84))
* **hatchet_docker:** start a task only with the operator's approval ([#105](https://github.com/jpe-ansible/ansible-collection-ci/issues/105)) ([7651b88](https://github.com/jpe-ansible/ansible-collection-ci/commit/7651b88bd319dd3dbd9a728e873b2e81b4049feb))
* **hatchet_docker:** take the approval of a coding task from a Slack button ([#109](https://github.com/jpe-ansible/ansible-collection-ci/issues/109)) ([0869555](https://github.com/jpe-ansible/ansible-collection-ci/commit/08695554d2596bf9fd61511f014f7ebc1c7e61ba))
* **hatchet_docker:** triage and score the backlog every hour ([#160](https://github.com/jpe-ansible/ansible-collection-ci/issues/160)) ([3296471](https://github.com/jpe-ansible/ansible-collection-ci/commit/32964719edf15c35ac58194744692aed62fee058))
* **hatchet:** send a failed review back to the coder, three attempts at most ([#70](https://github.com/jpe-ansible/ansible-collection-ci/issues/70)) ([a8bc429](https://github.com/jpe-ansible/ansible-collection-ci/commit/a8bc429e9b1004e48eb4c9736b3780be62ad359e))
* **hatchet:** send every finding on a pull request back to the coder ([#73](https://github.com/jpe-ansible/ansible-collection-ci/issues/73)) ([9242af7](https://github.com/jpe-ansible/ansible-collection-ci/commit/9242af724ddae09e93c4f9524812fce02e5031aa))
* import the ci roles ([#1](https://github.com/jpe-ansible/ansible-collection-ci/issues/1)) ([59228ff](https://github.com/jpe-ansible/ansible-collection-ci/commit/59228ff1e2510a7456fd50b42b82c9fc1bb4d9bb))
* level the registry and package cache roles ([#57](https://github.com/jpe-ansible/ansible-collection-ci/issues/57)) ([01023c1](https://github.com/jpe-ansible/ansible-collection-ci/commit/01023c1e829222b5cb1eda6b486f22def8b25ec1))
* meet the Ansible collection requirements ([#96](https://github.com/jpe-ansible/ansible-collection-ci/issues/96)) ([e735d53](https://github.com/jpe-ansible/ansible-collection-ci/commit/e735d539f7c45854c3c122d07c8e03b03cf4eac4))
* **openhands:** bring the role level with ansible-proxmox-apps ([#24](https://github.com/jpe-ansible/ansible-collection-ci/issues/24)) ([96fad32](https://github.com/jpe-ansible/ansible-collection-ci/commit/96fad32026507aa89cb932ea3777f730d22fcd9e))
* **openhands:** condense the coder's history by tokens ([#82](https://github.com/jpe-ansible/ansible-collection-ci/issues/82)) ([176513e](https://github.com/jpe-ansible/ansible-collection-ci/commit/176513e85272ff75ae03823fa7d9a503c4eaac2c))
* **openhands:** give each approved repository its own automation, profile and token ([#71](https://github.com/jpe-ansible/ansible-collection-ci/issues/71)) ([43d55f1](https://github.com/jpe-ansible/ansible-collection-ci/commit/43d55f1491d4d8b8a305c178b4ae1b34a9451d65))
* **openhands:** limit the thinking of one answer of the coder ([#86](https://github.com/jpe-ansible/ansible-collection-ci/issues/86)) ([276703b](https://github.com/jpe-ansible/ansible-collection-ci/commit/276703b5bc3b87085b18332a649e41ee1f0ccdb6))
* **openhands:** run Agent Canvas 1.55.0 with one pin and a package age rule ([#74](https://github.com/jpe-ansible/ansible-collection-ci/issues/74)) ([69e18aa](https://github.com/jpe-ansible/ansible-collection-ci/commit/69e18aaa9fd286f4afc3ed1bf0f5aa8d8cb6b547))
* **openhands:** take the coder model settings from one variable ([#89](https://github.com/jpe-ansible/ansible-collection-ci/issues/89)) ([73eb243](https://github.com/jpe-ansible/ansible-collection-ci/commit/73eb2433c213abc751e6cdd881227dd1ec289270))
* **openshell:** take over the role from ansible-proxmox-apps ([#22](https://github.com/jpe-ansible/ansible-collection-ci/issues/22)) ([c72bf17](https://github.com/jpe-ansible/ansible-collection-ci/commit/c72bf17b4d31ae7b5549e1eb30a9062a262b9bd2))
* **roles:** add herdr server and remote ([#135](https://github.com/jpe-ansible/ansible-collection-ci/issues/135)) ([1c6a742](https://github.com/jpe-ansible/ansible-collection-ci/commit/1c6a742225da06c5010257b8b8012583a9de69e0))
* **work-loop:** use the loop own tracker account ([#108](https://github.com/jpe-ansible/ansible-collection-ci/issues/108)) ([9eb32c8](https://github.com/jpe-ansible/ansible-collection-ci/commit/9eb32c8f4f23adb93413f9dcda15087709cb6e7f))


### Bug Fixes

* **agent_guest:** push the new files of a finished job ([#186](https://github.com/jpe-ansible/ansible-collection-ci/issues/186)) ([cd9a6b8](https://github.com/jpe-ansible/ansible-collection-ci/commit/cd9a6b82353938d23486ef11a2bb8dea2b4205a3))
* **agent_guest:** release the claim of a task whose unit does not start ([#193](https://github.com/jpe-ansible/ansible-collection-ci/issues/193)) ([5f4b76e](https://github.com/jpe-ansible/ansible-collection-ci/commit/5f4b76e068215ec17fa6b9f2055aa54b565db099))
* **agent_guest:** set the git identity of the job commits ([#188](https://github.com/jpe-ansible/ansible-collection-ci/issues/188)) ([c036950](https://github.com/jpe-ansible/ansible-collection-ci/commit/c03695061490b2b5edf668ea7afd2b3f3a2249f2))
* **agent_guest:** start the queue timer after a slow boot as well ([#35](https://github.com/jpe-ansible/ansible-collection-ci/issues/35)) ([cd36c32](https://github.com/jpe-ansible/ansible-collection-ci/commit/cd36c32308f813b5174ae22b86397491689ea9e1))
* **agent_sandbox:** read the proxy evidence by time and probe address ([#48](https://github.com/jpe-ansible/ansible-collection-ci/issues/48)) ([aa1d7f7](https://github.com/jpe-ansible/ansible-collection-ci/commit/aa1d7f74548005fe16169be851fc490cea272040))
* **agent_sandbox:** refresh the resolver workbook from a shallow clone and use local models only ([#45](https://github.com/jpe-ansible/ansible-collection-ci/issues/45)) ([64f4807](https://github.com/jpe-ansible/ansible-collection-ci/commit/64f4807f7d34dd87d421a603f70cbe51ca0cc86c))
* **agent_sandbox:** run the image that shows the progress of a job ([#206](https://github.com/jpe-ansible/ansible-collection-ci/issues/206)) ([4827247](https://github.com/jpe-ansible/ansible-collection-ci/commit/482724780a9596896481b95ba7ae281d9d55bbf3))
* **agent_sandbox:** run the sandbox scripts of nix-agent-sandbox 1.43.0 ([#36](https://github.com/jpe-ansible/ansible-collection-ci/issues/36)) ([d9524c5](https://github.com/jpe-ansible/ansible-collection-ci/commit/d9524c54f2357ebd653db0792fab9a8fa47a3ecb))
* **agent_sandbox:** set the settings directory in one place ([#209](https://github.com/jpe-ansible/ansible-collection-ci/issues/209)) ([6185295](https://github.com/jpe-ansible/ansible-collection-ci/commit/61852953493b206faf35257c74825ae4e4810199))
* **agent_sandbox:** track the image digest and test the dispatcher's access here ([#50](https://github.com/jpe-ansible/ansible-collection-ci/issues/50)) ([1c18f7f](https://github.com/jpe-ansible/ansible-collection-ci/commit/1c18f7f4c8449b1387ecadc85febc28b77a9b646))
* **agent-sandbox:** end the installed dispatcher with a line break ([#99](https://github.com/jpe-ansible/ansible-collection-ci/issues/99)) ([a767164](https://github.com/jpe-ansible/ansible-collection-ci/commit/a7671640126db23d8780d3ddc744c0aa0b55387c))
* **apt_cacher_ng:** allow the Audiobookshelf package source ([#179](https://github.com/jpe-ansible/ansible-collection-ci/issues/179)) ([ed4ca58](https://github.com/jpe-ansible/ansible-collection-ci/commit/ed4ca58eb6a10bcda81061bcef6e1c431ed926fc))
* **apt_cacher_ng:** keep the output of the password tasks out of the log ([#194](https://github.com/jpe-ansible/ansible-collection-ci/issues/194)) ([d069557](https://github.com/jpe-ansible/ansible-collection-ci/commit/d06955742d7ec990687ef07afa93435f9b8650ee))
* **cache:** refresh metadata and retain versioned files ([#125](https://github.com/jpe-ansible/ansible-collection-ci/issues/125)) ([8621012](https://github.com/jpe-ansible/ansible-collection-ci/commit/86210122f8669dd5c61c492f64cf06502923c901))
* **galaxy:** ship only the files of the collection ([#191](https://github.com/jpe-ansible/ansible-collection-ci/issues/191)) ([d1eb1a6](https://github.com/jpe-ansible/ansible-collection-ci/commit/d1eb1a6d87c6e02a6604e53f3afcf960fb673ab0))
* **git_mirror:** finish the first run before the first sync ([#127](https://github.com/jpe-ansible/ansible-collection-ci/issues/127)) ([d290012](https://github.com/jpe-ansible/ansible-collection-ci/commit/d290012aa5178ae10181c2390af2b49e8ae209e0))
* **git_mirror:** let the gate's user sign in beside root ([#122](https://github.com/jpe-ansible/ansible-collection-ci/issues/122)) ([701f260](https://github.com/jpe-ansible/ansible-collection-ci/commit/701f260ff2d1cc6159c453cb273f12f951d53789))
* **git_mirror:** write the agent's token mode as a number ([#132](https://github.com/jpe-ansible/ansible-collection-ci/issues/132)) ([e6c7a23](https://github.com/jpe-ansible/ansible-collection-ci/commit/e6c7a234f850a8ab894f7fbf6016a0cd5563ef86))
* **github_runner_arc:** give Docker networks the packet size of the pod network ([#126](https://github.com/jpe-ansible/ansible-collection-ci/issues/126)) ([b9d920f](https://github.com/jpe-ansible/ansible-collection-ci/commit/b9d920f9effbabc4b5b3cfd552884672c1b67652))
* **github_runner_arc:** install k3s as root in every inventory ([#32](https://github.com/jpe-ansible/ansible-collection-ci/issues/32)) ([ab430d3](https://github.com/jpe-ansible/ansible-collection-ci/commit/ab430d36211b465c8aaee1e334a691ab7756b51d))
* **github_runner:** empty the e2e environment file without a path ([#145](https://github.com/jpe-ansible/ansible-collection-ci/issues/145)) ([7669e4a](https://github.com/jpe-ansible/ansible-collection-ci/commit/7669e4ae4741258dec1394ca310f3d8ae3fec1ec))
* **github_runner:** hide the e2e environment file task output ([#154](https://github.com/jpe-ansible/ansible-collection-ci/issues/154)) ([ab70712](https://github.com/jpe-ansible/ansible-collection-ci/commit/ab707129963cb912435c3b92cb621e635cc9e0d0))
* **github_runner:** render the search token for the end-to-end tests ([#205](https://github.com/jpe-ansible/ansible-collection-ci/issues/205)) ([4c9c218](https://github.com/jpe-ansible/ansible-collection-ci/commit/4c9c21823d1dfde36e604ede56018aee4accba23))
* **github_runner:** set the original tree aside only after a complete copy ([#183](https://github.com/jpe-ansible/ansible-collection-ci/issues/183)) ([3a689d2](https://github.com/jpe-ansible/ansible-collection-ci/commit/3a689d227893d294d2811706c3556fe10532245d))
* **github_runner:** stop only pool units that have a unit file ([#38](https://github.com/jpe-ansible/ansible-collection-ci/issues/38)) ([3b2fc33](https://github.com/jpe-ansible/ansible-collection-ci/commit/3b2fc33adf194f515d1d954abefe253b6e7323b2))
* **hatchet_docker:** cap the length of one model answer ([#170](https://github.com/jpe-ansible/ansible-collection-ci/issues/170)) ([de6a398](https://github.com/jpe-ansible/ansible-collection-ci/commit/de6a398d5390730c8828f06ced13111f131db170))
* **hatchet_docker:** give no epic name to a card labelled epic ([#176](https://github.com/jpe-ansible/ansible-collection-ci/issues/176)) ([4294834](https://github.com/jpe-ansible/ansible-collection-ci/commit/4294834d18a5f0e42d47230e37592188f61f7c2c))
* **hatchet_docker:** give the backlog triage its own temperature ([#173](https://github.com/jpe-ansible/ansible-collection-ci/issues/173)) ([a0c67bb](https://github.com/jpe-ansible/ansible-collection-ci/commit/a0c67bba653c96dd5009091a70896dd60c0b1427))
* **hatchet_docker:** install both worker packages with one command ([#119](https://github.com/jpe-ansible/ansible-collection-ci/issues/119)) ([b543708](https://github.com/jpe-ansible/ansible-collection-ci/commit/b543708ca89729a631c5eb00032728c97345deed))
* **hatchet_docker:** pass the one-shot report in check mode ([#116](https://github.com/jpe-ansible/ansible-collection-ci/issues/116)) ([261c401](https://github.com/jpe-ansible/ansible-collection-ci/commit/261c401d7fcd12e324e7212ddbdca595ef09878d))
* **hatchet_docker:** reject mixed-revision check pages ([#139](https://github.com/jpe-ansible/ansible-collection-ci/issues/139)) ([6833fc4](https://github.com/jpe-ansible/ansible-collection-ci/commit/6833fc4572a283260d0861095c25f247b7628c70))
* **hatchet_docker:** use the model's own sampling values and a shorter limit per call ([#166](https://github.com/jpe-ansible/ansible-collection-ci/issues/166)) ([3f8c9f4](https://github.com/jpe-ansible/ansible-collection-ci/commit/3f8c9f43109994ad6b2a58d48551d5f439199693))
* **hatchet_docker:** wait for the end of Vikunja's request limit window ([#163](https://github.com/jpe-ansible/ansible-collection-ci/issues/163)) ([cccf160](https://github.com/jpe-ansible/ansible-collection-ci/commit/cccf160f1e4fe7adade82b748ac7900816fddb9c))
* **hatchet:** look up ready tasks by the openhands:ready label only ([#12](https://github.com/jpe-ansible/ansible-collection-ci/issues/12)) ([eddaf8d](https://github.com/jpe-ansible/ansible-collection-ci/commit/eddaf8d3ee04eb3b9be9e7d2c7888a44cc90bf58))
* **hatchet:** mint the work-loop read token from the OpenHands App ([#69](https://github.com/jpe-ansible/ansible-collection-ci/issues/69)) ([c161ad7](https://github.com/jpe-ansible/ansible-collection-ci/commit/c161ad77a01594a5e22c097153f948dbfdc6d60e))
* **hatchet:** use the openhands:ready label ([#8](https://github.com/jpe-ansible/ansible-collection-ci/issues/8)) ([3f4a02d](https://github.com/jpe-ansible/ansible-collection-ci/commit/3f4a02d3dbc0ff827135178fc6053fe7b1143b5e))
* **herdr_server:** configure the bridge only with its credentials ([#202](https://github.com/jpe-ansible/ansible-collection-ci/issues/202)) ([6b44188](https://github.com/jpe-ansible/ansible-collection-ci/commit/6b44188e8562ff27f2d0e7499a4151f65b1551ef))
* **openhands:** apply uv's package age rule over a repository's own setting ([#75](https://github.com/jpe-ansible/ansible-collection-ci/issues/75)) ([345e279](https://github.com/jpe-ansible/ansible-collection-ci/commit/345e279e12b4c2623e972c4d654c80c0787e8429))
* **renovate:** track every version pin ([#148](https://github.com/jpe-ansible/ansible-collection-ci/issues/148)) ([ec5f163](https://github.com/jpe-ansible/ansible-collection-ci/commit/ec5f163730cc34cec246c3035ef9316a02c42bfa))
* **roles:** sync shared roles with the source ([#10](https://github.com/jpe-ansible/ansible-collection-ci/issues/10)) ([ce12caa](https://github.com/jpe-ansible/ansible-collection-ci/commit/ce12caacb20f0ded79e59b36fdb0ec9138292918))
* start timers after a slow boot as well ([#15](https://github.com/jpe-ansible/ansible-collection-ci/issues/15)) ([655c4b0](https://github.com/jpe-ansible/ansible-collection-ci/commit/655c4b049b4ee0f6ffa65afe8f44267cd1ae6da3))
* **tests:** make the resolver test independent of the git configuration ([#103](https://github.com/jpe-ansible/ansible-collection-ci/issues/103)) ([cb3408c](https://github.com/jpe-ansible/ansible-collection-ci/commit/cb3408c6334f560827153caf57db16efdf82106c))
* **verdaccio_cache:** render the architecture without gathered facts ([#63](https://github.com/jpe-ansible/ansible-collection-ci/issues/63)) ([70cf421](https://github.com/jpe-ansible/ansible-collection-ci/commit/70cf421c25bf80b4b1db0d692eaecb811faec1dd))

## [0.29.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.28.0...v0.29.0) (2026-12-30)


### Features

* **git_mirror:** mirror single public repositories of other owners ([#215](https://github.com/jpe-ansible/ansible-collection-ci/issues/215)) ([0a4483a](https://github.com/jpe-ansible/ansible-collection-ci/commit/0a4483a9ceb07922c9c4f66c0e5f7b077ed5631a))

## [0.28.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.11...v0.28.0) (2026-12-30)


### Features

* **agent_sandbox:** run the image with a research job ([#212](https://github.com/jpe-ansible/ansible-collection-ci/issues/212)) ([46249d1](https://github.com/jpe-ansible/ansible-collection-ci/commit/46249d17cb3c71290059d9538cc23323c71cdfc1))

## [0.27.11](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.10...v0.27.11) (2026-12-30)


### Bug Fixes

* **agent_sandbox:** set the settings directory in one place ([#209](https://github.com/jpe-ansible/ansible-collection-ci/issues/209)) ([6185295](https://github.com/jpe-ansible/ansible-collection-ci/commit/61852953493b206faf35257c74825ae4e4810199))

## [0.27.10](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.9...v0.27.10) (2026-12-30)


### Bug Fixes

* **agent_sandbox:** run the image that shows the progress of a job ([#206](https://github.com/jpe-ansible/ansible-collection-ci/issues/206)) ([4827247](https://github.com/jpe-ansible/ansible-collection-ci/commit/482724780a9596896481b95ba7ae281d9d55bbf3))
* **github_runner:** render the search token for the end-to-end tests ([#205](https://github.com/jpe-ansible/ansible-collection-ci/issues/205)) ([4c9c218](https://github.com/jpe-ansible/ansible-collection-ci/commit/4c9c21823d1dfde36e604ede56018aee4accba23))

## [0.27.9](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.8...v0.27.9) (2026-12-29)


### Bug Fixes

* **herdr_server:** configure the bridge only with its credentials ([#202](https://github.com/jpe-ansible/ansible-collection-ci/issues/202)) ([6b44188](https://github.com/jpe-ansible/ansible-collection-ci/commit/6b44188e8562ff27f2d0e7499a4151f65b1551ef))

## [0.27.8](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.7...v0.27.8) (2026-12-29)


### Bug Fixes

* **agent_guest:** release the claim of a task whose unit does not start ([#193](https://github.com/jpe-ansible/ansible-collection-ci/issues/193)) ([5f4b76e](https://github.com/jpe-ansible/ansible-collection-ci/commit/5f4b76e068215ec17fa6b9f2055aa54b565db099))

## [0.27.7](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.6...v0.27.7) (2026-12-29)


### Bug Fixes

* **apt_cacher_ng:** keep the output of the password tasks out of the log ([#194](https://github.com/jpe-ansible/ansible-collection-ci/issues/194)) ([d069557](https://github.com/jpe-ansible/ansible-collection-ci/commit/d06955742d7ec990687ef07afa93435f9b8650ee))

## [0.27.6](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.5...v0.27.6) (2026-12-29)


### Bug Fixes

* **agent_guest:** set the git identity of the job commits ([#188](https://github.com/jpe-ansible/ansible-collection-ci/issues/188)) ([c036950](https://github.com/jpe-ansible/ansible-collection-ci/commit/c03695061490b2b5edf668ea7afd2b3f3a2249f2))
* **galaxy:** ship only the files of the collection ([#191](https://github.com/jpe-ansible/ansible-collection-ci/issues/191)) ([d1eb1a6](https://github.com/jpe-ansible/ansible-collection-ci/commit/d1eb1a6d87c6e02a6604e53f3afcf960fb673ab0))

## [0.27.5](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.4...v0.27.5) (2026-12-29)


### Bug Fixes

* **agent_guest:** push the new files of a finished job ([#186](https://github.com/jpe-ansible/ansible-collection-ci/issues/186)) ([cd9a6b8](https://github.com/jpe-ansible/ansible-collection-ci/commit/cd9a6b82353938d23486ef11a2bb8dea2b4205a3))

## [0.27.4](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.3...v0.27.4) (2026-12-28)


### Bug Fixes

* **github_runner:** set the original tree aside only after a complete copy ([#183](https://github.com/jpe-ansible/ansible-collection-ci/issues/183)) ([3a689d2](https://github.com/jpe-ansible/ansible-collection-ci/commit/3a689d227893d294d2811706c3556fe10532245d))

## [0.27.3](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.2...v0.27.3) (2026-12-28)


### Bug Fixes

* **apt_cacher_ng:** allow the Audiobookshelf package source ([#179](https://github.com/jpe-ansible/ansible-collection-ci/issues/179)) ([ed4ca58](https://github.com/jpe-ansible/ansible-collection-ci/commit/ed4ca58eb6a10bcda81061bcef6e1c431ed926fc))

## [0.27.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.1...v0.27.2) (2026-12-28)


### Bug Fixes

* **hatchet_docker:** give no epic name to a card labelled epic ([#176](https://github.com/jpe-ansible/ansible-collection-ci/issues/176)) ([4294834](https://github.com/jpe-ansible/ansible-collection-ci/commit/4294834d18a5f0e42d47230e37592188f61f7c2c))

## [0.27.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.27.0...v0.27.1) (2026-12-28)


### Bug Fixes

* **hatchet_docker:** give the backlog triage its own temperature ([#173](https://github.com/jpe-ansible/ansible-collection-ci/issues/173)) ([a0c67bb](https://github.com/jpe-ansible/ansible-collection-ci/commit/a0c67bba653c96dd5009091a70896dd60c0b1427))

## [0.27.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.26.2...v0.27.0) (2026-12-28)


### Features

* **github_runner:** hand the service domain to the jobs ([#169](https://github.com/jpe-ansible/ansible-collection-ci/issues/169)) ([ae7fb0c](https://github.com/jpe-ansible/ansible-collection-ci/commit/ae7fb0c8fd048efc9736324c8f3ec009139239be))


### Bug Fixes

* **hatchet_docker:** cap the length of one model answer ([#170](https://github.com/jpe-ansible/ansible-collection-ci/issues/170)) ([de6a398](https://github.com/jpe-ansible/ansible-collection-ci/commit/de6a398d5390730c8828f06ced13111f131db170))

## [0.26.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.26.1...v0.26.2) (2026-12-28)


### Bug Fixes

* **hatchet_docker:** use the model's own sampling values and a shorter limit per call ([#166](https://github.com/jpe-ansible/ansible-collection-ci/issues/166)) ([3f8c9f4](https://github.com/jpe-ansible/ansible-collection-ci/commit/3f8c9f43109994ad6b2a58d48551d5f439199693))

## [0.26.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.26.0...v0.26.1) (2026-12-28)


### Bug Fixes

* **hatchet_docker:** wait for the end of Vikunja's request limit window ([#163](https://github.com/jpe-ansible/ansible-collection-ci/issues/163)) ([cccf160](https://github.com/jpe-ansible/ansible-collection-ci/commit/cccf160f1e4fe7adade82b748ac7900816fddb9c))

## [0.26.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.25.0...v0.26.0) (2026-12-28)


### Features

* **hatchet_docker:** triage and score the backlog every hour ([#160](https://github.com/jpe-ansible/ansible-collection-ci/issues/160)) ([3296471](https://github.com/jpe-ansible/ansible-collection-ci/commit/32964719edf15c35ac58194744692aed62fee058))

## [0.25.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.24.1...v0.25.0) (2026-12-28)


### Features

* **hatchet_docker:** compute task priority from job size, epic and due date ([#157](https://github.com/jpe-ansible/ansible-collection-ci/issues/157)) ([655d397](https://github.com/jpe-ansible/ansible-collection-ci/commit/655d397b28eda6f6c304d67604e553d87ca911e5))

## [0.24.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.24.0...v0.24.1) (2026-12-27)


### Bug Fixes

* **github_runner:** hide the e2e environment file task output ([#154](https://github.com/jpe-ansible/ansible-collection-ci/issues/154)) ([ab70712](https://github.com/jpe-ansible/ansible-collection-ci/commit/ab707129963cb912435c3b92cb621e635cc9e0d0))

## [0.24.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.23.3...v0.24.0) (2026-12-27)


### Features

* **agent_guest:** manage the admin login of Cribl Edge ([#150](https://github.com/jpe-ansible/ansible-collection-ci/issues/150)) ([03bd8b7](https://github.com/jpe-ansible/ansible-collection-ci/commit/03bd8b7acb7f80773a2841faa094200c7d897ee8))

## [0.23.3](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.23.2...v0.23.3) (2026-12-27)


### Bug Fixes

* **renovate:** track every version pin ([#148](https://github.com/jpe-ansible/ansible-collection-ci/issues/148)) ([ec5f163](https://github.com/jpe-ansible/ansible-collection-ci/commit/ec5f163730cc34cec246c3035ef9316a02c42bfa))

## [0.23.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.23.1...v0.23.2) (2026-12-27)


### Bug Fixes

* **github_runner:** empty the e2e environment file without a path ([#145](https://github.com/jpe-ansible/ansible-collection-ci/issues/145)) ([7669e4a](https://github.com/jpe-ansible/ansible-collection-ci/commit/7669e4ae4741258dec1394ca310f3d8ae3fec1ec))

## [0.23.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.23.0...v0.23.1) (2026-12-27)


### Bug Fixes

* **hatchet_docker:** reject mixed-revision check pages ([#139](https://github.com/jpe-ansible/ansible-collection-ci/issues/139)) ([6833fc4](https://github.com/jpe-ansible/ansible-collection-ci/commit/6833fc4572a283260d0861095c25f247b7628c70))

## [0.23.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.22.6...v0.23.0) (2026-12-27)


### Features

* **roles:** add herdr server and remote ([#135](https://github.com/jpe-ansible/ansible-collection-ci/issues/135)) ([1c6a742](https://github.com/jpe-ansible/ansible-collection-ci/commit/1c6a742225da06c5010257b8b8012583a9de69e0))

## [0.22.6](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.22.5...v0.22.6) (2026-12-26)


### Bug Fixes

* **git_mirror:** write the agent's token mode as a number ([#132](https://github.com/jpe-ansible/ansible-collection-ci/issues/132)) ([e6c7a23](https://github.com/jpe-ansible/ansible-collection-ci/commit/e6c7a234f850a8ab894f7fbf6016a0cd5563ef86))

## [0.22.5](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.22.4...v0.22.5) (2026-12-26)


### Bug Fixes

* **cache:** refresh metadata and retain versioned files ([#125](https://github.com/jpe-ansible/ansible-collection-ci/issues/125)) ([8621012](https://github.com/jpe-ansible/ansible-collection-ci/commit/86210122f8669dd5c61c492f64cf06502923c901))

## [0.22.4](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.22.3...v0.22.4) (2026-12-26)


### Bug Fixes

* **git_mirror:** finish the first run before the first sync ([#127](https://github.com/jpe-ansible/ansible-collection-ci/issues/127)) ([d290012](https://github.com/jpe-ansible/ansible-collection-ci/commit/d290012aa5178ae10181c2390af2b49e8ae209e0))
* **github_runner_arc:** give Docker networks the packet size of the pod network ([#126](https://github.com/jpe-ansible/ansible-collection-ci/issues/126)) ([b9d920f](https://github.com/jpe-ansible/ansible-collection-ci/commit/b9d920f9effbabc4b5b3cfd552884672c1b67652))

## [0.22.3](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.22.2...v0.22.3) (2026-12-26)


### Bug Fixes

* **git_mirror:** let the gate's user sign in beside root ([#122](https://github.com/jpe-ansible/ansible-collection-ci/issues/122)) ([701f260](https://github.com/jpe-ansible/ansible-collection-ci/commit/701f260ff2d1cc6159c453cb273f12f951d53789))

## [0.22.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.22.1...v0.22.2) (2026-12-26)


### Bug Fixes

* **hatchet_docker:** install both worker packages with one command ([#119](https://github.com/jpe-ansible/ansible-collection-ci/issues/119)) ([b543708](https://github.com/jpe-ansible/ansible-collection-ci/commit/b543708ca89729a631c5eb00032728c97345deed))

## [0.22.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.22.0...v0.22.1) (2026-12-26)


### Bug Fixes

* **hatchet_docker:** pass the one-shot report in check mode ([#116](https://github.com/jpe-ansible/ansible-collection-ci/issues/116)) ([261c401](https://github.com/jpe-ansible/ansible-collection-ci/commit/261c401d7fcd12e324e7212ddbdca595ef09878d))

## [0.22.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.21.0...v0.22.0) (2026-12-26)


### Features

* **hatchet_docker:** give every development job its own run of 15 minutes ([#112](https://github.com/jpe-ansible/ansible-collection-ci/issues/112)) ([dd5b0f7](https://github.com/jpe-ansible/ansible-collection-ci/commit/dd5b0f7d5b4d9c7937059f8b24bb098c95a33831))
* **hatchet_docker:** run at most four development job checks at the same time ([#114](https://github.com/jpe-ansible/ansible-collection-ci/issues/114)) ([b0c4a84](https://github.com/jpe-ansible/ansible-collection-ci/commit/b0c4a849551f50c7e30ec5ee57f4fd87fcfabab3))
* **hatchet_docker:** take the approval of a coding task from a Slack button ([#109](https://github.com/jpe-ansible/ansible-collection-ci/issues/109)) ([0869555](https://github.com/jpe-ansible/ansible-collection-ci/commit/08695554d2596bf9fd61511f014f7ebc1c7e61ba))

## [0.21.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.20.0...v0.21.0) (2026-12-26)


### Features

* **work-loop:** use the loop own tracker account ([#108](https://github.com/jpe-ansible/ansible-collection-ci/issues/108)) ([9eb32c8](https://github.com/jpe-ansible/ansible-collection-ci/commit/9eb32c8f4f23adb93413f9dcda15087709cb6e7f))

## [0.20.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.19.0...v0.20.0) (2026-12-26)


### Features

* **hatchet_docker:** start a task only with the operator's approval ([#105](https://github.com/jpe-ansible/ansible-collection-ci/issues/105)) ([7651b88](https://github.com/jpe-ansible/ansible-collection-ci/commit/7651b88bd319dd3dbd9a728e873b2e81b4049feb))


### Bug Fixes

* **tests:** make the resolver test independent of the git configuration ([#103](https://github.com/jpe-ansible/ansible-collection-ci/issues/103)) ([cb3408c](https://github.com/jpe-ansible/ansible-collection-ci/commit/cb3408c6334f560827153caf57db16efdf82106c))

## [0.19.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.18.0...v0.19.0) (2026-12-26)


### Features

* **hatchet_docker:** start a task only when nothing open blocks it ([#100](https://github.com/jpe-ansible/ansible-collection-ci/issues/100)) ([ad7b907](https://github.com/jpe-ansible/ansible-collection-ci/commit/ad7b90774caf74a8a820da642554dec95e496d84))
* meet the Ansible collection requirements ([#96](https://github.com/jpe-ansible/ansible-collection-ci/issues/96)) ([e735d53](https://github.com/jpe-ansible/ansible-collection-ci/commit/e735d539f7c45854c3c122d07c8e03b03cf4eac4))


### Bug Fixes

* **agent-sandbox:** end the installed dispatcher with a line break ([#99](https://github.com/jpe-ansible/ansible-collection-ci/issues/99)) ([a767164](https://github.com/jpe-ansible/ansible-collection-ci/commit/a7671640126db23d8780d3ddc744c0aa0b55387c))

## [0.18.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.17.0...v0.18.0) (2026-12-25)


### Features

* **agent-sandbox:** return the change of a job without write access as a patch ([#95](https://github.com/jpe-ansible/ansible-collection-ci/issues/95)) ([874bec0](https://github.com/jpe-ansible/ansible-collection-ci/commit/874bec0a9ee44ce36761ddac7baa1ce7700d9818))

## [0.17.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.16.0...v0.17.0) (2026-12-25)


### Features

* **git_mirror:** check a pushed commit before it becomes a pull request ([#92](https://github.com/jpe-ansible/ansible-collection-ci/issues/92)) ([cc6ca10](https://github.com/jpe-ansible/ansible-collection-ci/commit/cc6ca107c932679a492b4ce01a0caf8cec4b6f8f))

## [0.16.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.15.0...v0.16.0) (2026-12-25)


### Features

* **openhands:** take the coder model settings from one variable ([#89](https://github.com/jpe-ansible/ansible-collection-ci/issues/89)) ([73eb243](https://github.com/jpe-ansible/ansible-collection-ci/commit/73eb2433c213abc751e6cdd881227dd1ec289270))

## [0.15.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.14.0...v0.15.0) (2026-12-25)


### Features

* **openhands:** give each approved repository its own automation, profile and token ([#71](https://github.com/jpe-ansible/ansible-collection-ci/issues/71)) ([43d55f1](https://github.com/jpe-ansible/ansible-collection-ci/commit/43d55f1491d4d8b8a305c178b4ae1b34a9451d65))
* **openhands:** limit the thinking of one answer of the coder ([#86](https://github.com/jpe-ansible/ansible-collection-ci/issues/86)) ([276703b](https://github.com/jpe-ansible/ansible-collection-ci/commit/276703b5bc3b87085b18332a649e41ee1f0ccdb6))


### Bug Fixes

* **hatchet:** mint the work-loop read token from the OpenHands App ([#69](https://github.com/jpe-ansible/ansible-collection-ci/issues/69)) ([c161ad7](https://github.com/jpe-ansible/ansible-collection-ci/commit/c161ad77a01594a5e22c097153f948dbfdc6d60e))

## [0.14.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.13.0...v0.14.0) (2026-12-25)


### Features

* **openhands:** condense the coder's history by tokens ([#82](https://github.com/jpe-ansible/ansible-collection-ci/issues/82)) ([176513e](https://github.com/jpe-ansible/ansible-collection-ci/commit/176513e85272ff75ae03823fa7d9a503c4eaac2c))

## [0.13.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.12.0...v0.13.0) (2026-12-25)


### Features

* **hatchet_docker:** accept coding tasks whose rollout follows the merge ([#76](https://github.com/jpe-ansible/ansible-collection-ci/issues/76)) ([4c5e0c6](https://github.com/jpe-ansible/ansible-collection-ci/commit/4c5e0c651ddbce733b6ef23cd3ea6ff52d031dae))
* **hatchet_docker:** list the blocked tasks in the audit ([#80](https://github.com/jpe-ansible/ansible-collection-ci/issues/80)) ([ae79b52](https://github.com/jpe-ansible/ansible-collection-ci/commit/ae79b528f93039358143e869a206e58d9d637c1d))
* **hatchet_docker:** name what a waiting pull request waits for ([#78](https://github.com/jpe-ansible/ansible-collection-ci/issues/78)) ([74d8c02](https://github.com/jpe-ansible/ansible-collection-ci/commit/74d8c02839e5edd9b8f295a821c8cfc8b3b049af))

## [0.12.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.11.0...v0.12.0) (2026-12-25)


### Features

* **agent_sandbox:** install the host scripts from the pinned job image ([#53](https://github.com/jpe-ansible/ansible-collection-ci/issues/53)) ([0e1f32e](https://github.com/jpe-ansible/ansible-collection-ci/commit/0e1f32eb73831b46ba531856f1cc6ca2852b2b98))
* **hatchet:** send a failed review back to the coder, three attempts at most ([#70](https://github.com/jpe-ansible/ansible-collection-ci/issues/70)) ([a8bc429](https://github.com/jpe-ansible/ansible-collection-ci/commit/a8bc429e9b1004e48eb4c9736b3780be62ad359e))
* **hatchet:** send every finding on a pull request back to the coder ([#73](https://github.com/jpe-ansible/ansible-collection-ci/issues/73)) ([9242af7](https://github.com/jpe-ansible/ansible-collection-ci/commit/9242af724ddae09e93c4f9524812fce02e5031aa))
* **openhands:** run Agent Canvas 1.55.0 with one pin and a package age rule ([#74](https://github.com/jpe-ansible/ansible-collection-ci/issues/74)) ([69e18aa](https://github.com/jpe-ansible/ansible-collection-ci/commit/69e18aaa9fd286f4afc3ed1bf0f5aa8d8cb6b547))


### Bug Fixes

* **openhands:** apply uv's package age rule over a repository's own setting ([#75](https://github.com/jpe-ansible/ansible-collection-ci/issues/75)) ([345e279](https://github.com/jpe-ansible/ansible-collection-ci/commit/345e279e12b4c2623e972c4d654c80c0787e8429))

## [0.11.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.10.1...v0.11.0) (2026-12-24)


### Features

* describe the arguments of opentofu_cli and openshell ([#66](https://github.com/jpe-ansible/ansible-collection-ci/issues/66)) ([c6367d8](https://github.com/jpe-ansible/ansible-collection-ci/commit/c6367d8ca4acc7520f29dd9586fc83afaeda298b))

## [0.10.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.10.0...v0.10.1) (2026-12-24)


### Bug Fixes

* **verdaccio_cache:** render the architecture without gathered facts ([#63](https://github.com/jpe-ansible/ansible-collection-ci/issues/63)) ([70cf421](https://github.com/jpe-ansible/ansible-collection-ci/commit/70cf421c25bf80b4b1db0d692eaecb811faec1dd))

## [0.10.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.9.0...v0.10.0) (2026-12-24)


### Features

* **git_mirror:** take every site value from the deployment ([#59](https://github.com/jpe-ansible/ansible-collection-ci/issues/59)) ([cc6f133](https://github.com/jpe-ansible/ansible-collection-ci/commit/cc6f1336fc4201362c7c0887cd315ed0d0cdd4e1))

## [0.9.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.8.0...v0.9.0) (2026-12-24)


### Features

* **agent:** qwen-code-local run j-b13e6657f6bfd60b ([29b239c](https://github.com/jpe-ansible/ansible-collection-ci/commit/29b239c5b889d4c916d240bf28c607486e449775))
* describe the arguments of the package cache roles ([#56](https://github.com/jpe-ansible/ansible-collection-ci/issues/56)) ([29b239c](https://github.com/jpe-ansible/ansible-collection-ci/commit/29b239c5b889d4c916d240bf28c607486e449775))
* level the registry and package cache roles ([#57](https://github.com/jpe-ansible/ansible-collection-ci/issues/57)) ([01023c1](https://github.com/jpe-ansible/ansible-collection-ci/commit/01023c1e829222b5cb1eda6b486f22def8b25ec1))

## [0.8.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.7.0...v0.8.0) (2026-12-24)


### Features

* **github_runner:** neutral defaults and described arguments for both runner roles ([#51](https://github.com/jpe-ansible/ansible-collection-ci/issues/51)) ([9f16bea](https://github.com/jpe-ansible/ansible-collection-ci/commit/9f16bea4c6bb8559a92b662427cb04a4b4e243ae))


### Bug Fixes

* **agent_sandbox:** track the image digest and test the dispatcher's access here ([#50](https://github.com/jpe-ansible/ansible-collection-ci/issues/50)) ([1c18f7f](https://github.com/jpe-ansible/ansible-collection-ci/commit/1c18f7f4c8449b1387ecadc85febc28b77a9b646))

## [0.7.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.6.0...v0.7.0) (2026-12-24)


### Features

* **agent:** qwen-code-local run j-98d2568df074cc6d ([84d60e8](https://github.com/jpe-ansible/ansible-collection-ci/commit/84d60e818a1574944afd5bfe29b48dccaef7752e))
* **hatchet_docker:** sort the backlog every hour, with a size and possible duplicates ([#41](https://github.com/jpe-ansible/ansible-collection-ci/issues/41)) ([182b281](https://github.com/jpe-ansible/ansible-collection-ci/commit/182b28134a3765e1c3c3c8c40033c16a42219532))


### Bug Fixes

* **agent_sandbox:** read the proxy evidence by time and probe address ([#48](https://github.com/jpe-ansible/ansible-collection-ci/issues/48)) ([aa1d7f7](https://github.com/jpe-ansible/ansible-collection-ci/commit/aa1d7f74548005fe16169be851fc490cea272040))
* **agent_sandbox:** refresh the resolver workbook from a shallow clone and use local models only ([#45](https://github.com/jpe-ansible/ansible-collection-ci/issues/45)) ([64f4807](https://github.com/jpe-ansible/ansible-collection-ci/commit/64f4807f7d34dd87d421a603f70cbe51ca0cc86c))

## [0.6.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.5.2...v0.6.0) (2026-12-24)


### Features

* **agent:** qwen-code-local run j-a1792b3a946a4c5c ([3b2fc33](https://github.com/jpe-ansible/ansible-collection-ci/commit/3b2fc33adf194f515d1d954abefe253b6e7323b2))


### Bug Fixes

* **github_runner:** stop only pool units that have a unit file ([#38](https://github.com/jpe-ansible/ansible-collection-ci/issues/38)) ([3b2fc33](https://github.com/jpe-ansible/ansible-collection-ci/commit/3b2fc33adf194f515d1d954abefe253b6e7323b2))

## [0.5.2](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.5.1...v0.5.2) (2026-12-24)


### Bug Fixes

* **agent_guest:** start the queue timer after a slow boot as well ([#35](https://github.com/jpe-ansible/ansible-collection-ci/issues/35)) ([cd36c32](https://github.com/jpe-ansible/ansible-collection-ci/commit/cd36c32308f813b5174ae22b86397491689ea9e1))
* **agent_sandbox:** run the sandbox scripts of nix-agent-sandbox 1.43.0 ([#36](https://github.com/jpe-ansible/ansible-collection-ci/issues/36)) ([d9524c5](https://github.com/jpe-ansible/ansible-collection-ci/commit/d9524c54f2357ebd653db0792fab9a8fa47a3ecb))

## [0.5.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.5.0...v0.5.1) (2026-12-24)


### Bug Fixes

* **github_runner_arc:** install k3s as root in every inventory ([#32](https://github.com/jpe-ansible/ansible-collection-ci/issues/32)) ([ab430d3](https://github.com/jpe-ansible/ansible-collection-ci/commit/ab430d36211b465c8aaee1e334a691ab7756b51d))

## [0.5.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.4.0...v0.5.0) (2026-12-24)


### Features

* **agent_sandbox:** bring the role level with ansible-proxmox-apps ([#29](https://github.com/jpe-ansible/ansible-collection-ci/issues/29)) ([5efea01](https://github.com/jpe-ansible/ansible-collection-ci/commit/5efea015398700a28a6898189f0bd5015ae540e7))

## [0.4.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.3.0...v0.4.0) (2026-12-24)


### Features

* **agent_guest:** take over the role from ansible-proxmox-ai ([#23](https://github.com/jpe-ansible/ansible-collection-ci/issues/23)) ([f6c9cf4](https://github.com/jpe-ansible/ansible-collection-ci/commit/f6c9cf432b0ce5106829320be2937919c09c85c6))
* **openhands:** bring the role level with ansible-proxmox-apps ([#24](https://github.com/jpe-ansible/ansible-collection-ci/issues/24)) ([96fad32](https://github.com/jpe-ansible/ansible-collection-ci/commit/96fad32026507aa89cb932ea3777f730d22fcd9e))
* **openshell:** take over the role from ansible-proxmox-apps ([#22](https://github.com/jpe-ansible/ansible-collection-ci/issues/22)) ([c72bf17](https://github.com/jpe-ansible/ansible-collection-ci/commit/c72bf17b4d31ae7b5549e1eb30a9062a262b9bd2))

## [0.3.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.2.1...v0.3.0) (2026-12-23)


### Features

* **agent:** qwen-code-qwencloud run j-393a5908e53dfddc ([67279d0](https://github.com/jpe-ansible/ansible-collection-ci/commit/67279d0f0668eaa5f59fafc86e352bba3c7cdf31))
* **github_runner:** level the runner roles with their originals ([#18](https://github.com/jpe-ansible/ansible-collection-ci/issues/18)) ([67279d0](https://github.com/jpe-ansible/ansible-collection-ci/commit/67279d0f0668eaa5f59fafc86e352bba3c7cdf31))
* **hatchet_docker:** bring the role level with ansible-proxmox-apps ([#19](https://github.com/jpe-ansible/ansible-collection-ci/issues/19)) ([141ef66](https://github.com/jpe-ansible/ansible-collection-ci/commit/141ef66e6e1d66d5b3fe6b5d1cddb9b27557147e))

## [0.2.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.2.0...v0.2.1) (2026-12-23)


### Bug Fixes

* start timers after a slow boot as well ([#15](https://github.com/jpe-ansible/ansible-collection-ci/issues/15)) ([655c4b0](https://github.com/jpe-ansible/ansible-collection-ci/commit/655c4b049b4ee0f6ffa65afe8f44267cd1ae6da3))

## [0.2.0](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.1.1...v0.2.0) (2026-12-22)


### Features

* **agent:** qwen-code-local run j-a98bebfb156e65a4 ([eddaf8d](https://github.com/jpe-ansible/ansible-collection-ci/commit/eddaf8d3ee04eb3b9be9e7d2c7888a44cc90bf58))


### Bug Fixes

* **hatchet:** look up ready tasks by the openhands:ready label only ([#12](https://github.com/jpe-ansible/ansible-collection-ci/issues/12)) ([eddaf8d](https://github.com/jpe-ansible/ansible-collection-ci/commit/eddaf8d3ee04eb3b9be9e7d2c7888a44cc90bf58))

## [0.1.1](https://github.com/jpe-ansible/ansible-collection-ci/compare/v0.1.0...v0.1.1) (2026-12-21)


### Bug Fixes

* **hatchet:** use the openhands:ready label ([#8](https://github.com/jpe-ansible/ansible-collection-ci/issues/8)) ([3f4a02d](https://github.com/jpe-ansible/ansible-collection-ci/commit/3f4a02d3dbc0ff827135178fc6053fe7b1143b5e))
* **roles:** sync shared roles with the source ([#10](https://github.com/jpe-ansible/ansible-collection-ci/issues/10)) ([ce12caa](https://github.com/jpe-ansible/ansible-collection-ci/commit/ce12caacb20f0ded79e59b36fdb0ec9138292918))

## 0.1.0 (2026-12-19)


### Features

* import the ci roles ([#1](https://github.com/jpe-ansible/ansible-collection-ci/issues/1)) ([59228ff](https://github.com/jpe-ansible/ansible-collection-ci/commit/59228ff1e2510a7456fd50b42b82c9fc1bb4d9bb))

## Changelog
