import argparse

from liveloop.app import main

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description="LiveLoop operation console")
    parser.add_argument("--open-game",action="store_true",help="open the configured local game with the panel")
    args=parser.parse_args()
    main(open_game=args.open_game)
