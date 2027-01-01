# CHANGELOG

<!-- version list -->

## v0.25.2 (2027-01-01)

### Bug Fixes

- **deps**: Require mashumaro 3.17 or later
  ([#255](https://github.com/MartinHjelmare/aiortm/pull/255),
  [`a4e0c0a`](https://github.com/MartinHjelmare/aiortm/commit/a4e0c0aa1084594375f133e74ca40846c5496399))


## v0.25.1 (2026-12-27)

### Bug Fixes

- Keep response data out of the transport error text
  ([#254](https://github.com/MartinHjelmare/aiortm/pull/254),
  [`7e1dacb`](https://github.com/MartinHjelmare/aiortm/commit/7e1dacbf0b499806348840193438893ae5171059))

### Documentation

- Correct the release section of the contributing guide
  ([#252](https://github.com/MartinHjelmare/aiortm/pull/252),
  [`87652c8`](https://github.com/MartinHjelmare/aiortm/commit/87652c8edd5592fd7eccc7fa0919ee53f9c456bf))


## v0.25.0 (2026-12-27)

### Bug Fixes

- Remove the original aiohttp exception from the transport errors
  ([#249](https://github.com/MartinHjelmare/aiortm/pull/249),
  [`4a8c199`](https://github.com/MartinHjelmare/aiortm/commit/4a8c1999336144c8e8b23c4ee7cfca2135031609))

### Breaking Changes

- TransportError and its subclasses no longer have the client_error attribute. Use
  TransportResponseError.status for the HTTP status of the response.


## v0.24.1 (2026-12-27)

### Bug Fixes

- Log the safe details of an invalid response at debug level
  ([#245](https://github.com/MartinHjelmare/aiortm/pull/245),
  [`b51c1e0`](https://github.com/MartinHjelmare/aiortm/commit/b51c1e0d89b99fe65da65b923c2f913f7418951b))


## v0.24.0 (2026-12-27)

### Bug Fixes

- Normalise RTM responses in one module ([#244](https://github.com/MartinHjelmare/aiortm/pull/244),
  [`2f37e66`](https://github.com/MartinHjelmare/aiortm/commit/2f37e6604cad88148690ecc46a461b80134dc858))

### Features

- Return a typed model from get_token and check_token
  ([#243](https://github.com/MartinHjelmare/aiortm/pull/243),
  [`ba5ca0a`](https://github.com/MartinHjelmare/aiortm/commit/ba5ca0aa5745ba1833533349acccc706c226a2b9))

### Breaking Changes

- Auth.get_token and Auth.check_token return AuthResponse in place of a dict. Read attributes in
  place of keys, for example result.user.id in place of result["user"]["id"].


## v0.23.0 (2026-12-27)

### Features

- Report deleted tasks in tasks.get_list with last_sync
  ([#242](https://github.com/MartinHjelmare/aiortm/pull/242),
  [`0e7115b`](https://github.com/MartinHjelmare/aiortm/commit/0e7115bbace254648b6417ebeb7e12a2b95e72b6))


## v0.22.0 (2026-12-27)

### Bug Fixes

- Remove the full query string from the transport error text
  ([#241](https://github.com/MartinHjelmare/aiortm/pull/241),
  [`565e583`](https://github.com/MartinHjelmare/aiortm/commit/565e58335f45eeca985231d5f2738fa18d5065db))

### Features

- Raise RateLimitError when the API rejects a request for the rate limit
  ([#240](https://github.com/MartinHjelmare/aiortm/pull/240),
  [`d8e6ff5`](https://github.com/MartinHjelmare/aiortm/commit/d8e6ff5f00bb81a39fdfd568588b043860290730))


## v0.21.1 (2026-12-27)

### Bug Fixes

- Raise AioRTMError for timeouts and invalid responses
  ([#239](https://github.com/MartinHjelmare/aiortm/pull/239),
  [`b2489e8`](https://github.com/MartinHjelmare/aiortm/commit/b2489e8bf76308cdc8201ab734ccfa234c694d7c))


## v0.21.0 (2026-12-26)

### Bug Fixes

- Fix parameter parsing, credentials file mode and error output in the CLI
  ([#236](https://github.com/MartinHjelmare/aiortm/pull/236),
  [`195cbd8`](https://github.com/MartinHjelmare/aiortm/commit/195cbd878c080b2b3e1b3b6a883497b6c5547e36))

- Keep secrets out of the exception text ([#237](https://github.com/MartinHjelmare/aiortm/pull/237),
  [`fa7bc2e`](https://github.com/MartinHjelmare/aiortm/commit/fa7bc2ea9057e76f061cd46d45aabc62dbafe098))

- Parse has_due_time of a task correctly ([#234](https://github.com/MartinHjelmare/aiortm/pull/234),
  [`a5369c3`](https://github.com/MartinHjelmare/aiortm/commit/a5369c34c495d762f4fa78203b26fbfdcae30d15))

- Parse postponed of a task as a count ([#235](https://github.com/MartinHjelmare/aiortm/pull/235),
  [`9827121`](https://github.com/MartinHjelmare/aiortm/commit/9827121d12db0890ad044473b3af2c8918c98fa3))

### Documentation

- Add usage example to the README ([#233](https://github.com/MartinHjelmare/aiortm/pull/233),
  [`eeb3b26`](https://github.com/MartinHjelmare/aiortm/commit/eeb3b26b3c4799a3984873e8dddaba0388c269af))

### Features

- Add filter parameter to tasks.get_list ([#238](https://github.com/MartinHjelmare/aiortm/pull/238),
  [`d21e607`](https://github.com/MartinHjelmare/aiortm/commit/d21e607cf263cdebc27311b4bcf4329937da0888))


## v0.20.1 (2026-09-05)

### Bug Fixes

- Handle tags/participants deserialization for non-empty values
  ([#216](https://github.com/MartinHjelmare/aiortm/pull/216),
  [`721898a`](https://github.com/MartinHjelmare/aiortm/commit/721898a86f121c356f377bbffbf8d6a5bab74806))


## v0.20.0 (2026-08-13)

### Features

- Improve aiohttp error handling ([#204](https://github.com/MartinHjelmare/aiortm/pull/204),
  [`cb17e28`](https://github.com/MartinHjelmare/aiortm/commit/cb17e28e0be4a95b12ff825b864b5533b8a73eb6))


## v0.19.0 (2026-08-11)

### Features

- Add lists.delete method ([#202](https://github.com/MartinHjelmare/aiortm/pull/202),
  [`ff34db3`](https://github.com/MartinHjelmare/aiortm/commit/ff34db30ac40a9152a508bef865c8370359e82b7))


## v0.18.0 (2026-08-11)

### Features

- Add lists.set_name method ([#201](https://github.com/MartinHjelmare/aiortm/pull/201),
  [`d745dcf`](https://github.com/MartinHjelmare/aiortm/commit/d745dcf6549339d1d9ade1056e12e3630af23fdd))

### Breaking Changes

- Replace ListAddResponse with ListActionResponse.


## v0.17.0 (2026-08-09)

### Features

- Add tasks.notes sub-model and fix notes read model
  ([#200](https://github.com/MartinHjelmare/aiortm/pull/200),
  [`cda1a49`](https://github.com/MartinHjelmare/aiortm/commit/cda1a49e519e3479c55273578104e48d72f0cd5b))


## v0.16.0 (2026-08-08)

### Features

- Add tasks.set_due_date method ([#199](https://github.com/MartinHjelmare/aiortm/pull/199),
  [`1d49047`](https://github.com/MartinHjelmare/aiortm/commit/1d490470ff86b3ba7a4a98202d8f25b89cd6825b))


## v0.15.0 (2026-08-08)

### Features

- Add tasks.uncomplete method ([#198](https://github.com/MartinHjelmare/aiortm/pull/198),
  [`273457e`](https://github.com/MartinHjelmare/aiortm/commit/273457eb4c95663bf0d16f4ee2a3b31c52807362))


## v0.14.0 (2026-08-08)

### Features

- Add rtm.lists model with get_list and add methods
  ([#197](https://github.com/MartinHjelmare/aiortm/pull/197),
  [`8af1c35`](https://github.com/MartinHjelmare/aiortm/commit/8af1c355ce23c87e926d69d27bf2d184a049183e))


## v0.13.0 (2026-08-07)

### Features

- Add cli credentials file ([#195](https://github.com/MartinHjelmare/aiortm/pull/195),
  [`4721fb4`](https://github.com/MartinHjelmare/aiortm/commit/4721fb4cba6a0383448f825a1e3dcd1892658b34))


## v0.12.0 (2026-03-06)

### Chores

- Require Python 3.13 ([#162](https://github.com/MartinHjelmare/aiortm/pull/162),
  [`441e406`](https://github.com/MartinHjelmare/aiortm/commit/441e40675a30045679802176f6e40927ce2da140))

### Breaking Changes

- Drop support for Python 3.12


## v0.11.0 (2025-08-04)

### Features

- Require kwargs in all model methods with paremeters
  ([#143](https://github.com/MartinHjelmare/aiortm/pull/143),
  [`a3cefa1`](https://github.com/MartinHjelmare/aiortm/commit/a3cefa18ea1eebed86718f2ac10e3c20e692ddbd))

### Breaking Changes

- All model methods that have parameters now require kwargs.


## v0.10.0 (2025-02-16)

### Features

- Return token response from check_token ([#124](https://github.com/MartinHjelmare/aiortm/pull/124),
  [`9d05bf5`](https://github.com/MartinHjelmare/aiortm/commit/9d05bf5e34216e748cbedf51fe12fa82f54b1952))


## v0.9.45 (2025-02-06)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.12
  ([`a82ac08`](https://github.com/MartinHjelmare/aiortm/commit/a82ac088319f8f4b2dd9ba72f1f5c2d8e6449ae1))


## v0.9.44 (2024-12-19)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.11
  ([`fe0b00d`](https://github.com/MartinHjelmare/aiortm/commit/fe0b00df8f1fc798fc695025826bc510a91485db))


## v0.9.43 (2024-12-09)

### Bug Fixes

- **deps**: Update dependency ciso8601 to v2.3.2
  ([`14efdac`](https://github.com/MartinHjelmare/aiortm/commit/14efdacaa9bba879d7396ba116973d4a1d7b4f71))


## v0.9.42 (2024-12-06)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.10
  ([`e0f0bf7`](https://github.com/MartinHjelmare/aiortm/commit/e0f0bf78e12180d1b103557b385c3d1d68f941f1))


## v0.9.41 (2024-12-04)

### Bug Fixes

- **deps**: Update dependency typer to v0.15.1
  ([`441bb11`](https://github.com/MartinHjelmare/aiortm/commit/441bb118895aa33e3dde1c81ccfbac669184d346))


## v0.9.40 (2024-12-03)

### Bug Fixes

- **deps**: Update dependency typer to ^0.15.0
  ([`e3b8b2e`](https://github.com/MartinHjelmare/aiortm/commit/e3b8b2e3c287795bc4eb913d4fa68370b98bf60f))


## v0.9.39 (2024-12-02)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.9
  ([`768a514`](https://github.com/MartinHjelmare/aiortm/commit/768a514429f2fd6f24f6164e1e56221dca65a00d))


## v0.9.38 (2024-12-02)

### Bug Fixes

- **deps**: Update dependency yarl to v1.18.3
  ([`fe30887`](https://github.com/MartinHjelmare/aiortm/commit/fe308876cc2d468ca25ae1538eb3d0b2a7ae2ba2))


## v0.9.37 (2024-11-29)

### Bug Fixes

- **deps**: Update dependency typer to ^0.14.0
  ([`0e817d5`](https://github.com/MartinHjelmare/aiortm/commit/0e817d532c2c11820e052bd3c0f7e4cdef3c24d3))


## v0.9.36 (2024-11-27)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.8
  ([`cf2d14a`](https://github.com/MartinHjelmare/aiortm/commit/cf2d14a234e184f9b424a05f89f3dada6b9b07f1))


## v0.9.35 (2024-11-23)

### Bug Fixes

- **deps**: Update dependency mashumaro to v3.15
  ([`db556b6`](https://github.com/MartinHjelmare/aiortm/commit/db556b63325f7c6b35e542aaa7e7845592e03027))


## v0.9.34 (2024-11-21)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.7
  ([`9c0c296`](https://github.com/MartinHjelmare/aiortm/commit/9c0c296f33b9eaf7156e6ade3f6e711f35034b1c))


## v0.9.33 (2024-11-21)

### Bug Fixes

- **deps**: Update dependency yarl to v1.18.0
  ([`057cf35`](https://github.com/MartinHjelmare/aiortm/commit/057cf351330bebbb5d0e6a1f652f2a95469e4c11))


## v0.9.32 (2024-11-20)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.6
  ([`964d5f0`](https://github.com/MartinHjelmare/aiortm/commit/964d5f08d4afce180ec8d0f0092663070e94c460))


## v0.9.31 (2024-11-19)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.5
  ([`0c86d77`](https://github.com/MartinHjelmare/aiortm/commit/0c86d77edb5bbc4a6f93edd8d9131d62c7187850))


## v0.9.30 (2024-11-19)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.4
  ([`9b967df`](https://github.com/MartinHjelmare/aiortm/commit/9b967df534c54f2170ea66306c7685fdc1a37323))


## v0.9.29 (2024-11-19)

### Bug Fixes

- **deps**: Update dependency typer to v0.13.1
  ([`2ef23fe`](https://github.com/MartinHjelmare/aiortm/commit/2ef23feae6956a213ae1506578c25811deacec78))


## v0.9.28 (2024-11-17)

### Bug Fixes

- **deps**: Update dependency yarl to v1.17.2
  ([`0122fe0`](https://github.com/MartinHjelmare/aiortm/commit/0122fe0c476836cd59f9b13277d0d57708ba16aa))


## v0.9.27 (2024-11-15)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.2
  ([`e82faba`](https://github.com/MartinHjelmare/aiortm/commit/e82faba935fff07adb42436f76adf631d5fdf219))


## v0.9.26 (2024-11-14)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.11.1
  ([#112](https://github.com/MartinHjelmare/aiortm/pull/112),
  [`910f5b5`](https://github.com/MartinHjelmare/aiortm/commit/910f5b5524c4c588dd84724a65e18c8ae4abd6c2))


## v0.9.25 (2024-11-08)

### Bug Fixes

- **deps**: Update dependency typer to ^0.13.0
  ([`14fd0f3`](https://github.com/MartinHjelmare/aiortm/commit/14fd0f31f617f9e3eb125fdedd0519116fb81856))


## v0.9.24 (2024-11-02)

### Bug Fixes

- **deps**: Update dependency rich to v13.9.4
  ([`0230340`](https://github.com/MartinHjelmare/aiortm/commit/0230340e6137194e615242dc84c495edd4991d24))


## v0.9.23 (2024-10-31)

### Bug Fixes

- **deps**: Update dependency yarl to v1.17.1
  ([`3563069`](https://github.com/MartinHjelmare/aiortm/commit/35630697a539026a9b1159486308b96ed0af6971))


## v0.9.22 (2024-10-29)

### Bug Fixes

- **deps**: Update dependency yarl to v1.17.0
  ([`68b8116`](https://github.com/MartinHjelmare/aiortm/commit/68b811699ddc4bf2f312be44daf93dd43ec91158))


## v0.9.21 (2024-10-24)

### Bug Fixes

- **deps**: Update dependency mashumaro to v3.14
  ([`b973284`](https://github.com/MartinHjelmare/aiortm/commit/b9732847bb2e97e89ca3b57ebcd6c48e98a7732e))


## v0.9.20 (2024-10-22)

### Bug Fixes

- **deps**: Update dependency rich to v13.9.3
  ([`010bf41`](https://github.com/MartinHjelmare/aiortm/commit/010bf414d9dbdb0cdfe0cffab01a205a3e455a42))


## v0.9.19 (2024-10-22)

### Bug Fixes

- **deps**: Update dependency yarl to v1.16.0
  ([`553fbff`](https://github.com/MartinHjelmare/aiortm/commit/553fbff4a82c1ea5ed1c7e0fe9e20d58b628e4e8))


## v0.9.18 (2024-10-18)

### Bug Fixes

- **deps**: Update dependency yarl to v1.15.5
  ([`6075294`](https://github.com/MartinHjelmare/aiortm/commit/607529403f9607833f450f9f1653de5dac67cbcb))


## v0.9.17 (2024-10-16)

### Bug Fixes

- **deps**: Update dependency yarl to v1.15.4
  ([`0cd956e`](https://github.com/MartinHjelmare/aiortm/commit/0cd956ec75858580ac4b9a0875775998a4a9627e))


## v0.9.16 (2024-10-16)

### Bug Fixes

- **deps**: Update dependency yarl to v1.15.3
  ([`058b430`](https://github.com/MartinHjelmare/aiortm/commit/058b430147e2cc8054d3d50aacbc2c9f4242adcf))


## v0.9.15 (2024-10-13)

### Bug Fixes

- **deps**: Update dependency yarl to v1.15.2
  ([`049ae15`](https://github.com/MartinHjelmare/aiortm/commit/049ae15398eb701a974477e221a9ddc87f84d807))


## v0.9.14 (2024-10-13)

### Bug Fixes

- **deps**: Update dependency yarl to v1.15.1
  ([`47fff68`](https://github.com/MartinHjelmare/aiortm/commit/47fff68d202a5768d37ec2afcdf00d1830c4ae0d))


## v0.9.13 (2024-10-12)

### Bug Fixes

- **deps**: Update dependency yarl to v1.15.0
  ([`4240f11`](https://github.com/MartinHjelmare/aiortm/commit/4240f11779b86e47506939623ca3b85fd8ba001f))


## v0.9.12 (2024-10-11)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.10
  ([`c5d563d`](https://github.com/MartinHjelmare/aiortm/commit/c5d563da079fda06cc8905955a7902892e471100))


## v0.9.11 (2024-10-08)

### Bug Fixes

- **deps**: Update dependency yarl to v1.14.0
  ([`39888ed`](https://github.com/MartinHjelmare/aiortm/commit/39888ed617599b6ad40206e0916ba44fe63e3d8f))


## v0.9.10 (2024-10-04)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.9
  ([`afc3447`](https://github.com/MartinHjelmare/aiortm/commit/afc3447f5238f2044d74f2d9462c8a0c7624fee7))


## v0.9.9 (2024-10-04)

### Bug Fixes

- **deps**: Update dependency rich to v13.9.2
  ([`ffe7b64`](https://github.com/MartinHjelmare/aiortm/commit/ffe7b6460e370a5a9df7251c654694f4f5a694d8))


## v0.9.8 (2024-10-01)

### Bug Fixes

- **deps**: Update dependency rich to v13.9.0
  ([`6ccc20c`](https://github.com/MartinHjelmare/aiortm/commit/6ccc20cbfa3815cc451846cde4c16fd78a82c2a6))


## v0.9.7 (2024-09-29)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.8
  ([`fa1c3e6`](https://github.com/MartinHjelmare/aiortm/commit/fa1c3e67d664639600b227e5b9c8c275439f2c92))


## v0.9.6 (2024-09-28)

### Bug Fixes

- **deps**: Update dependency yarl to v1.13.1
  ([`295bc14`](https://github.com/MartinHjelmare/aiortm/commit/295bc14c6ee589451adfc53f3e32017598b9c24e))


## v0.9.5 (2024-09-28)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.7
  ([`ae43d45`](https://github.com/MartinHjelmare/aiortm/commit/ae43d45fcc360424596ae9c8eb9525c069f99f45))


## v0.9.4 (2024-09-27)

### Bug Fixes

- **deps**: Update dependency yarl to v1.13.0
  ([`fcff65e`](https://github.com/MartinHjelmare/aiortm/commit/fcff65e0d7c724f0d8bcfd4bddf9d1bfac0ceb6a))


## v0.9.3 (2024-09-25)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.6
  ([`14a2696`](https://github.com/MartinHjelmare/aiortm/commit/14a26965fffaaa505d31fb3d63d1f760f067e883))


## v0.9.2 (2024-09-24)

### Bug Fixes

- **deps**: Update dependency yarl to v1.12.1
  ([`27d2e96`](https://github.com/MartinHjelmare/aiortm/commit/27d2e96abdb65f8296f65a28d97ae07262785afd))


## v0.9.1 (2024-09-21)

### Bug Fixes

- **deps**: Update dependency typer to ^0.12.0
  ([`e63eb17`](https://github.com/MartinHjelmare/aiortm/commit/e63eb17aaa65ca36fdd1583fe132839186b7d73b))


## v0.9.0 (2024-09-21)

### Chores

- Run copier copy ([#106](https://github.com/MartinHjelmare/aiortm/pull/106),
  [`ca06ee9`](https://github.com/MartinHjelmare/aiortm/commit/ca06ee93329dc3f3831dbde1357fbd766aaf22f5))

### Breaking Changes

- Drop support for python 3.9, 3.10 and 3.11


## v0.8.29 (2024-09-10)

### Bug Fixes

- **deps**: Update dependency yarl to v1.11.1
  ([`17175b7`](https://github.com/MartinHjelmare/aiortm/commit/17175b76c934da85c1b3387ca13ffe557819eb85))


## v0.8.28 (2024-09-09)

### Bug Fixes

- **deps**: Update dependency yarl to v1.11.0
  ([`63f35da`](https://github.com/MartinHjelmare/aiortm/commit/63f35dad7788fc941213e1ee41959c2acdc565c9))


## v0.8.27 (2024-09-07)

### Bug Fixes

- **deps**: Update dependency yarl to v1.10.0
  ([`c473c42`](https://github.com/MartinHjelmare/aiortm/commit/c473c4297bf6503c7706863037bb4d1cf93a3f27))


## v0.8.26 (2024-09-05)

### Bug Fixes

- **deps**: Update dependency yarl to v1.9.11
  ([`01df052`](https://github.com/MartinHjelmare/aiortm/commit/01df052aa8559aa85421472b6a14a9b250aa356b))


## v0.8.25 (2024-09-04)

### Bug Fixes

- **deps**: Update dependency yarl to v1.9.9
  ([`9c1fa43`](https://github.com/MartinHjelmare/aiortm/commit/9c1fa4399be4896c6a0a066cc57a2a20db20c104))


## v0.8.24 (2024-09-04)

### Bug Fixes

- **deps**: Update dependency yarl to v1.9.8
  ([`e757b27`](https://github.com/MartinHjelmare/aiortm/commit/e757b27f2ac49184b4ae74c83ed0d9c660ae3505))


## v0.8.23 (2024-09-02)

### Bug Fixes

- **deps**: Update dependency yarl to v1.9.7
  ([`0208836`](https://github.com/MartinHjelmare/aiortm/commit/02088364066825a3d015752abb438c6a5bf0564f))


## v0.8.22 (2024-08-31)

### Bug Fixes

- **deps**: Update dependency yarl to v1.9.6
  ([`b0ebab8`](https://github.com/MartinHjelmare/aiortm/commit/b0ebab80ea523a603fb3c06d0b5476eceb3da479))


## v0.8.21 (2024-08-31)

### Bug Fixes

- **deps**: Update dependency yarl to v1.9.5
  ([`6c1bf8f`](https://github.com/MartinHjelmare/aiortm/commit/6c1bf8f041c45afe7adcac3f86b5c505104a6b5a))


## v0.8.20 (2024-08-20)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.5
  ([`77bdb8a`](https://github.com/MartinHjelmare/aiortm/commit/77bdb8a6ae9662c02382083db7bec3a94762a381))


## v0.8.19 (2024-08-18)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.4
  ([`e119d69`](https://github.com/MartinHjelmare/aiortm/commit/e119d69ddb21ffdb0bc2df62a02e9ba48016b847))


## v0.8.18 (2024-08-10)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.3
  ([`0daf613`](https://github.com/MartinHjelmare/aiortm/commit/0daf613ccac7f4e72e38483f4cc7dffadc803e25))


## v0.8.17 (2024-08-08)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.2
  ([`fd48468`](https://github.com/MartinHjelmare/aiortm/commit/fd48468776ef2461280e822640d189b86d0090dd))


## v0.8.16 (2024-08-05)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.1
  ([`ea3f658`](https://github.com/MartinHjelmare/aiortm/commit/ea3f658aabbab5ea8fccce69c0fa32f3b0de0515))


## v0.8.15 (2024-07-31)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.10.0
  ([`23d3314`](https://github.com/MartinHjelmare/aiortm/commit/23d331451959e4264adc471706202477550ad592))


## v0.8.14 (2024-06-15)

### Bug Fixes

- **deps**: Update dependency mashumaro to v3.13.1
  ([`b336f70`](https://github.com/MartinHjelmare/aiortm/commit/b336f705e6744487e8723821cbb4faed54975147))


## v0.8.13 (2024-04-30)

### Bug Fixes

- **deps**: Update dependency mashumaro to v3.13
  ([`c4b9b77`](https://github.com/MartinHjelmare/aiortm/commit/c4b9b77f6ced5e687046716ff1938c354839348c))


## v0.8.12 (2024-04-16)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.9.5
  ([`738fc70`](https://github.com/MartinHjelmare/aiortm/commit/738fc700c61e852a52f3ef900037d0287671f86e))


## v0.8.11 (2024-04-11)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.9.4
  ([`bbba061`](https://github.com/MartinHjelmare/aiortm/commit/bbba061ae7b837120616bc6e91d08167729c259d))


## v0.8.10 (2024-01-30)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.9.3
  ([`4ca600f`](https://github.com/MartinHjelmare/aiortm/commit/4ca600f61357c7bf9dc99a0d084c9216aaae7b6f))


## v0.8.9 (2024-01-29)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.9.2
  ([`b8e0755`](https://github.com/MartinHjelmare/aiortm/commit/b8e0755498f7ee128cd7bf17aa0d8688c328a5fe))


## v0.8.8 (2024-01-28)

### Bug Fixes

- **deps**: Update dependency mashumaro to v3.12
  ([`86d05e2`](https://github.com/MartinHjelmare/aiortm/commit/86d05e270615322ce7dc16081b65131e92cc11e1))


## v0.8.7 (2023-12-06)

### Bug Fixes

- **deps**: Update dependency yarl to v1.9.4
  ([`52378f9`](https://github.com/MartinHjelmare/aiortm/commit/52378f9a32f713d68f51429f2aaba6b532602095))


## v0.8.6 (2023-11-26)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.9.1
  ([`25fe179`](https://github.com/MartinHjelmare/aiortm/commit/25fe1794b06d6411bb098adb68515d7997ff0930))


## v0.8.5 (2023-11-24)

### Bug Fixes

- **deps**: Update dependency mashumaro to v3.11
  ([`5f05149`](https://github.com/MartinHjelmare/aiortm/commit/5f0514956be9ee1fb0ce2128d02a92b6a2206839))


## v0.8.4 (2023-11-21)

### Bug Fixes

- **deps**: Update dependency yarl to v1.9.3
  ([`fe85f9f`](https://github.com/MartinHjelmare/aiortm/commit/fe85f9f3270314e2446825729b922894a91e7b31))


## v0.8.3 (2023-11-20)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.9.0
  ([#91](https://github.com/MartinHjelmare/aiortm/pull/91),
  [`3a52285`](https://github.com/MartinHjelmare/aiortm/commit/3a522854942dbdcdf586ba836fa05379e3f648c9))


## v0.8.2 (2023-11-07)

### Bug Fixes

- Use correct task parse parameter ([#90](https://github.com/MartinHjelmare/aiortm/pull/90),
  [`fde09af`](https://github.com/MartinHjelmare/aiortm/commit/fde09afe8b36074f198bb1c322670a73184967d4))


## v0.8.1 (2023-11-05)

### Bug Fixes

- Unpin ciso8601 ([#89](https://github.com/MartinHjelmare/aiortm/pull/89),
  [`1881504`](https://github.com/MartinHjelmare/aiortm/commit/1881504514883c1b39a72e8a4afee8127b98f37d))


## v0.8.0 (2023-11-05)

### Features

- Export common names ([#88](https://github.com/MartinHjelmare/aiortm/pull/88),
  [`1895e29`](https://github.com/MartinHjelmare/aiortm/commit/1895e29d29289785d4965c087a21f46501506e37))


## v0.7.0 (2023-11-05)

### Features

- Replace pydantic with mashumaro ([#87](https://github.com/MartinHjelmare/aiortm/pull/87),
  [`89b51ba`](https://github.com/MartinHjelmare/aiortm/commit/89b51ba83dcfa87cb7545a6e4e4cfd2e1e65a926))


## v0.6.4 (2023-10-18)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.8.6
  ([`2cd7486`](https://github.com/MartinHjelmare/aiortm/commit/2cd7486a605595063caf0b45cac1cee985107716))

- **deps**: Update dependency pydantic to v1.10.13
  ([`c15ea42`](https://github.com/MartinHjelmare/aiortm/commit/c15ea42b0be43a45cf811f53e0ec7985532e1106))


## v0.6.3 (2023-03-23)

### Bug Fixes

- **deps**: Update dependency pydantic to v1.10.7
  ([`1b02f21`](https://github.com/MartinHjelmare/aiortm/commit/1b02f21189d5fad0d56c4223b4e96c8aa85a9ced))


## v0.6.2 (2023-03-16)

### Bug Fixes

- **deps**: Update dependency pydantic to v1.10.6
  ([`3f2efa9`](https://github.com/MartinHjelmare/aiortm/commit/3f2efa9ffb7d5047a5486431d40575ae7025ce82))


## v0.6.1 (2023-03-15)

### Bug Fixes

- **deps**: Update dependency aiohttp to v3.8.4
  ([`2e51dea`](https://github.com/MartinHjelmare/aiortm/commit/2e51dea02cce04d03beb692fb89225d8f631b0c7))


## v0.6.0 (2023-01-05)

### Features

- Add tasks set name ([#64](https://github.com/MartinHjelmare/aiortm/pull/64),
  [`43bf55e`](https://github.com/MartinHjelmare/aiortm/commit/43bf55e5543e9909c5551fc0a3b469ebaaffdaf9))


## v0.5.0 (2023-01-05)

### Features

- Add tasks model foundation ([#62](https://github.com/MartinHjelmare/aiortm/pull/62),
  [`a469860`](https://github.com/MartinHjelmare/aiortm/commit/a4698605b8448306788d6460fc2bbbc0202e03c3))


## v0.4.0 (2023-01-01)

### Features

- Add contacts model ([#59](https://github.com/MartinHjelmare/aiortm/pull/59),
  [`54e3144`](https://github.com/MartinHjelmare/aiortm/commit/54e31441c4b5b09e84f470f77d1c41f515c0f220))

- Add contacts model ([#59](https://github.com/MartinHjelmare/aiortm/pull/59),
  [`9cd8273`](https://github.com/MartinHjelmare/aiortm/commit/9cd8273103ecc713b7997ac93818b2162be11ef7))


## v0.3.1 (2022-07-24)

### Bug Fixes

- Bump elekang/python-semantic-release to v7.29.7
  ([#27](https://github.com/MartinHjelmare/aiortm/pull/27),
  [`e23d059`](https://github.com/MartinHjelmare/aiortm/commit/e23d059bde9c4d1825ae5c4d7e0acaa1426eecc6))

### Documentation

- Remove contributors section ([#21](https://github.com/MartinHjelmare/aiortm/pull/21),
  [`bbc385e`](https://github.com/MartinHjelmare/aiortm/commit/bbc385eb52aec686b5a1556ed7aaeb1e54af0631))


## v0.3.0 (2022-07-20)

### Features

- Add cli command to run any api method
  ([`f488c4a`](https://github.com/MartinHjelmare/aiortm/commit/f488c4ac25bf4046529eba3341f4fc7fd1d537e8))


## v0.2.0 (2022-05-20)

- Initial Release
