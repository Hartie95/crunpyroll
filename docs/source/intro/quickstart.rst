Quick Start
===========

The next few steps serve as a quick start to see Crunpyroll in action.

Example
----------------------

Here's a quick example code. This script will login with a device code, search for Attack on Titan series, and print the seasons of the show.
    
    .. code-block:: python

        import crunpyroll
        import asyncio
        from crunpyroll.enums import DeviceAuthState

        def on_code(code, state):
            if state is DeviceAuthState.CODE_READY:
                print(f"Open {code.verification_uri} and enter {code.user_code}")

        client = crunpyroll.Client(
            on_tokens_changed=lambda tokens: tokens.save("tokens.json"),
            locale="it-IT"
        )
        async def main():
            # Start client and login with a device code
            await client.start(device_code_callback=on_code)
            # Search for Attack on Titan
            query = await client.search("Attack On Titan")
            series_id = query.items[0].id
            print(series_id)
            # Retrieve all seasons of the series
            seasons = await client.get_seasons(series_id)
            print(seasons)

        asyncio.run(main())

Enjoy the API
-------------

That was just a quick overview. In the next few pages of the introduction, we'll take a much more in-depth look of what
we have just done above.