class YellowPagesPipeline:
    def process_item(self, item, spider):
        # Example of processing each item
        # Here we simply print the URL, but you could save it to a database or file
        print(f"Found URL: {item['url']}")
        return item